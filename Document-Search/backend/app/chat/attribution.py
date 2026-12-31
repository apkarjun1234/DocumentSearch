"""Evidence-weighted source attribution and document grouping for AI Chat.

Methodology (transparent, explainable estimate — not objectively measured truth):
1. Segment the completed answer into factual claims/sentences.
2. Match cited claims against the cited chunks. For uncited claims, infer a
   link only when a passage has strong lexical overlap, compatible numbers and
   negation, and is not ambiguous across documents. These links are estimates.
3. For each cited chunk on a claim, weight the claim proportionally by:
      claim_length_weight * evidence_overlap_ratio
   divided across citations on that claim. Overlap checks shared non-stopword
   tokens and numbers/codes between the claim and the cited excerpt (plus basic
   prefix stemming), so citations backed by concrete evidence carry more weight
   than weakly connected citations. A minimum overlap and matching numbers are
   required, but this heuristic cannot prove entailment. Retrieval scores are NOT used
   to compute contribution percentages.
4. Exclude chunks without a supported claim link.
5. Aggregate chunk weights by unique document and normalize with
   largest-remainder rounding to 1 decimal place so contributing documents sum
   to exactly 100.0% (a single contributing document is always 100.0%).
6. Store each chunk's own normalized share separately (also summing to 100.0%)
   so multi-chunk documents are never double-counted.
7. When no reliable evidence links exist, mark attribution "unavailable" with
   total_contribution=None and do not invent percentages.
"""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal

from app.search.routes import extract_content_terms

_CITATION_RE = re.compile(r"\[S(\d+)\]")
_MARKDOWN_NOISE_RE = re.compile(r"[`*_>#~]+")
_CLAIM_SPLIT_RE = re.compile(
    r"(?:\n+|(?<=[.!?])\s+(?=[A-Z0-9\"'(•\-])|"
    r"(?<=[.!?])\s+(?=\[S\d+\]\s+"
    r"(?:states?|says?|specifies|mentions?|provides?|shows?|reports?|"
    r"describes?|indicates?|and\s+\[S\d+\])))",
    re.IGNORECASE,
)
_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_NUMERIC_TOKEN_RE = re.compile(r"\b\d+(?:[.,]\d+)?%?\b")
_NEGATION_RE = re.compile(
    r"\b(?:no|not|never|neither|nor|without|cannot|can't|isn't|doesn't|don't)\b",
    re.IGNORECASE,
)
_INVENTORY_RE = re.compile(r"\b(?:document name|file name)\s*:", re.IGNORECASE)
_FILENAME_RE = re.compile(
    r"\b[\w.-]+\.(?:pdf|docx?|xlsx?|csv|txt|md|pptx?)\b", re.IGNORECASE
)
_DISALLOWED_CLAIM_PREFIXES = (
    "sources:",
    "source:",
    "references:",
    "reference:",
)


def _token_stem(token: str) -> str:
    """Lightweight suffix trim for matching simple inflections (e.g., days/day)."""
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _evidence_tokens(text: str) -> set[str]:
    cleaned = _MARKDOWN_NOISE_RE.sub(" ", _CITATION_RE.sub(" ", text))
    terms = {_token_stem(t) for t in extract_content_terms(cleaned)}
    numbers = {
        n.replace(",", "").rstrip("%") for n in _NUMERIC_TOKEN_RE.findall(cleaned)
    }
    return terms | numbers


def _extract_claims(answer_text: str) -> list[str]:
    if not answer_text or not answer_text.strip():
        return []
    text = _CODE_BLOCK_RE.sub(" ", answer_text)
    claims: list[str] = []
    for raw in _CLAIM_SPLIT_RE.split(text):
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", raw).strip()
        if not line or line.endswith(":"):
            continue
        if line.casefold().startswith(_DISALLOWED_CLAIM_PREFIXES):
            continue
        # Skip pure markdown headings without citation content.
        if raw.lstrip().startswith("#") and not _CITATION_RE.search(line):
            continue
        claims.append(line)
    return claims


def _evidence_windows(excerpt: str) -> list[str]:
    """Include adjacent sentences when one claim summarizes both."""
    passages = _extract_claims(excerpt)
    return passages + [
        f"{first} {second}" for first, second in zip(passages, passages[1:])
    ]


def extract_passage_sentences(excerpt: str) -> list[str]:
    """Return complete sentence-like substrings without adding or rewriting facts."""
    return [
        sentence
        for sentence in _extract_claims(excerpt)
        if sentence in excerpt
        and re.search(r"[.!?][\"')\]]*$", sentence)
        and len(re.findall(r"\w+", sentence)) >= 5
    ]


def _largest_remainder_percentages(
    weights: dict[str, float], decimals: int = 1
) -> dict[str, float]:
    """Normalize positive weights so rounded values sum to exactly 100.0."""
    positive = {k: v for k, v in weights.items() if v > 0}
    if not positive:
        return {}
    if len(positive) == 1:
        only = next(iter(positive))
        return {only: 100.0}

    scale = 10**decimals
    target = 100 * scale
    total = sum(positive.values())

    raw_units: dict[str, float] = {k: (v / total) * target for k, v in positive.items()}
    floored: dict[str, int] = {k: int(u) for k, u in raw_units.items()}
    remainder = target - sum(floored.values())

    order = sorted(
        positive.keys(),
        key=lambda k: (-(raw_units[k] - floored[k]), -positive[k], k),
    )
    for key in order[:remainder]:
        floored[key] += 1

    return {k: float(Decimal(floored[k]) / Decimal(scale)) for k in positive}


def _document_key(source: dict) -> str:
    doc_id = source.get("document_id")
    if doc_id is not None:
        return str(doc_id)
    return f"name:{source.get('document_name', '')}"


def extractive_attribution(sources: list[dict]) -> dict:
    """Describe shares of directly displayed excerpt text, not model influence.

    Callers provide at most one excerpt for each document.
    """
    weights = {
        str(source["source_identifier"]): float(
            source.get("_quoted_characters", len(source["source_excerpt"]))
        )
        for source in sources
        if source.get("source_identifier") and source.get("source_excerpt")
    }
    shares = _largest_remainder_percentages(weights)
    selected = []
    for source in sources:
        identifier = str(source.get("source_identifier", ""))
        if identifier in shares:
            result = {**source, "contribution_percentage": shares[identifier]}
            result.pop("_quoted_characters", None)
            selected.append(result)
    return {
        "attribution_status": "extractive",
        "total_contribution": 100.0 if selected else None,
        "used_sources": selected,
        "document_sources": group_document_sources(selected),
    }


def compute_evidence_attribution(answer_text: str, sources: list[dict]) -> dict:
    """Estimate claim-to-passage links across chunks and unique documents.

    Returns:
      - attribution_status: "available" | "partial" | "unavailable"
      - total_contribution: 100.0 | None
      - used_sources: list[dict] (only evidence-linked chunks, each with its own
        normalized chunk-level contribution_percentage summing to 100.0)
      - document_contributions: dict[document_key, float] summing to 100.0
      - document_sources: list[dict] (grouped unique documents)
    """
    if not answer_text or not sources:
        return {
            "attribution_status": "unavailable",
            "total_contribution": None,
            "used_sources": [],
            "document_contributions": {},
            "document_sources": [],
        }

    by_identifier = {
        str(src["source_identifier"]): src
        for src in sources
        if src.get("source_identifier")
    }
    chunk_weights: dict[str, float] = defaultdict(float)
    claims = _extract_claims(answer_text)
    matched_claims = 0

    for claim in claims:
        all_citations = _CITATION_RE.findall(claim)
        cited_ids = list(
            dict.fromkeys(
                f"S{num}"
                for num in _CITATION_RE.findall(claim)
                if f"S{num}" in by_identifier
            )
        )
        claim_text = _MARKDOWN_NOISE_RE.sub(" ", _CITATION_RE.sub(" ", claim)).strip()
        claim_tokens = _evidence_tokens(claim_text)
        claim_weight = float(max(1, len(claim_tokens) or len(claim_text.split())))
        if not cited_ids and not all_citations:
            # Models sometimes omit citations entirely. Match each uncited claim
            # against individual sentences, never against retrieval scores alone.
            # Ambiguous matches across documents are deliberately not attributed.
            matches: list[tuple[float, str]] = []
            claim_numbers = set(_NUMERIC_TOKEN_RE.findall(claim_text))
            for sid, source in by_identifier.items():
                excerpt = str(source.get("source_excerpt") or "")
                # A file listing identifies a filename; it does not establish
                # what the named document says about a subject.
                if _INVENTORY_RE.search(excerpt) and _FILENAME_RE.search(claim_text):
                    continue
                best = 0.0
                for passage in _extract_claims(excerpt):
                    passage_tokens = _evidence_tokens(passage)
                    shared = claim_tokens & passage_tokens
                    if len(shared) < 3 or not claim_tokens:
                        continue
                    if not claim_numbers <= set(_NUMERIC_TOKEN_RE.findall(passage)):
                        continue
                    if bool(_NEGATION_RE.search(claim_text)) != bool(
                        _NEGATION_RE.search(passage)
                    ):
                        continue
                    overlap = len(shared) / len(claim_tokens)
                    if overlap >= 0.65:
                        best = max(best, overlap)
                if best:
                    matches.append((best, sid))
            matches.sort(reverse=True)
            if matches:
                best, sid = matches[0]
                best_doc = _document_key(by_identifier[sid])
                ambiguous = any(
                    score >= best - 0.1
                    and _document_key(by_identifier[other]) != best_doc
                    for score, other in matches[1:]
                )
                if not ambiguous:
                    chunk_weights[sid] += claim_weight * best
                    matched_claims += 1
            continue
        if not cited_ids:
            continue
        per_citation_base = claim_weight / len(cited_ids)
        matched_citations = 0

        for sid in cited_ids:
            source = by_identifier[sid]
            excerpt = str(source.get("source_excerpt") or "")
            if _INVENTORY_RE.search(excerpt) and _FILENAME_RE.search(claim_text):
                continue
            claim_numbers = set(_NUMERIC_TOKEN_RE.findall(claim_text))
            for passage in _evidence_windows(excerpt):
                passage_tokens = _evidence_tokens(passage)
                if len(claim_tokens & passage_tokens) < 2 or not claim_tokens:
                    continue
                overlap = len(claim_tokens & passage_tokens) / len(claim_tokens)
                if overlap < 0.5 or not claim_numbers <= set(
                    _NUMERIC_TOKEN_RE.findall(passage)
                ):
                    continue
                if bool(_NEGATION_RE.search(claim_text)) != bool(
                    _NEGATION_RE.search(passage)
                ):
                    continue
                chunk_weights[sid] += per_citation_base * overlap
                matched_citations += 1
                break
        if matched_citations == len(cited_ids):
            matched_claims += 1

    if not chunk_weights:
        return {
            "attribution_status": "unavailable",
            "total_contribution": None,
            "used_sources": [],
            "document_contributions": {},
            "document_sources": [],
        }

    # Aggregate raw weights per unique document before normalizing.
    doc_weights: dict[str, float] = defaultdict(float)
    for sid, weight in chunk_weights.items():
        doc_weights[_document_key(by_identifier[sid])] += weight

    chunk_pcts = _largest_remainder_percentages(dict(chunk_weights), decimals=1)
    doc_pcts = _largest_remainder_percentages(dict(doc_weights), decimals=1)

    used_sources: list[dict] = []
    for source in sources:
        sid = str(source.get("source_identifier", ""))
        if sid not in chunk_weights:
            continue
        updated = dict(source)
        updated["contribution_percentage"] = chunk_pcts.get(sid, 0.0)
        used_sources.append(updated)

    document_sources = group_document_sources(used_sources, doc_pcts)
    return {
        "attribution_status": "available"
        if matched_claims == len(claims)
        else "partial",
        "total_contribution": 100.0,
        "used_sources": used_sources,
        "document_contributions": doc_pcts,
        "document_sources": document_sources,
    }


def supported_claim_answer(
    answer_text: str, sources: list[dict]
) -> tuple[str, dict] | None:
    """Keep only complete claims that independently pass the evidence matcher."""
    supported = []
    for claim in _extract_claims(answer_text):
        if (
            compute_evidence_attribution(claim, sources)["attribution_status"]
            == "available"
        ):
            supported.append(claim)
    if not supported:
        return None
    content = (
        supported[0]
        if len(supported) == 1
        else "\n\n".join(f"- {claim}" for claim in supported)
    )
    attribution = compute_evidence_attribution(content, sources)
    if attribution["attribution_status"] != "available":
        return None
    attribution["attribution_status"] = "filtered"
    return content, attribution


def group_document_sources(
    sources: list[dict],
    document_contributions: dict[str, float] | None = None,
) -> list[dict]:
    """Group chunk-level source dicts into unique document-level entries."""
    if not sources:
        return []
    grouped: dict[str, dict] = {}
    for source in sources:
        key = _document_key(source)
        if key not in grouped:
            grouped[key] = {
                "document_id": source.get("document_id"),
                "document_name": source.get("document_name", ""),
                "document_format": source.get("document_format"),
                "contribution_percentage": None,
                "chunk_ids": [],
                "page_numbers": [],
                "max_relevance_score": float(source.get("relevance_score") or 0.0),
                "snippets": [],
                "_pct_sum": 0.0,
                "_has_pct": False,
            }
        entry = grouped[key]
        chunk_id = source.get("chunk_id")
        if chunk_id and chunk_id not in entry["chunk_ids"]:
            entry["chunk_ids"].append(chunk_id)
        page_number = source.get("page_number")
        if page_number is not None and page_number not in entry["page_numbers"]:
            entry["page_numbers"].append(page_number)
        score = float(source.get("relevance_score") or 0.0)
        if score > entry["max_relevance_score"]:
            entry["max_relevance_score"] = score
        pct = source.get("contribution_percentage")
        if pct is not None:
            entry["_pct_sum"] += float(pct)
            entry["_has_pct"] = True
        entry["snippets"].append(
            {
                "source_identifier": source.get("source_identifier", ""),
                "chunk_id": source.get("chunk_id", ""),
                "page_number": page_number,
                "section_name": source.get("section_name"),
                "source_excerpt": source.get("source_excerpt", ""),
                "relevance_score": score,
                "contribution_percentage": pct,
            }
        )

    results: list[dict] = []
    for key, entry in grouped.items():
        if document_contributions is not None and key in document_contributions:
            entry["contribution_percentage"] = document_contributions[key]
        elif entry["_has_pct"]:
            entry["contribution_percentage"] = round(entry["_pct_sum"], 1)
        entry.pop("_pct_sum", None)
        entry.pop("_has_pct", None)
        entry["page_numbers"].sort()
        results.append(entry)

    results.sort(
        key=lambda item: (
            -(
                item["contribution_percentage"]
                if item["contribution_percentage"] is not None
                else -1.0
            ),
            -item["max_relevance_score"],
            item["document_name"].casefold(),
        )
    )
    return results
