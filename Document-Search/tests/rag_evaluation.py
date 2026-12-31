"""Score recorded RAG observations without accessing or changing application data.

See fixtures/rag_evaluation/README.md for observation and review instructions.
"""

import argparse
import json
from pathlib import Path


def _ratio(numerator: int | float, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def evaluate(dataset: dict, observations: list[dict]) -> dict:
    documents = {item["id"] for item in dataset["documents"]}
    cases = {item["id"]: item for item in dataset["cases"]}
    if len(cases) != len(dataset["cases"]) or len(documents) != len(
        dataset["documents"]
    ):
        raise ValueError("Fixture document and case IDs must be unique.")
    by_id = {}
    for observation in observations:
        case_id = observation["id"]
        if case_id not in cases or case_id in by_id:
            raise ValueError(f"Unknown or duplicate observation: {case_id}")
        for field in ("retrieved_documents", "context_documents", "source_documents"):
            value = observation.get(field)
            if value is not None and (
                not isinstance(value, list) or set(value) - documents
            ):
                raise ValueError(f"{case_id}: invalid {field}.")
        by_id[case_id] = observation

    recall_sum = 0.0
    recall_cases = 0
    context_recall_sum = 0.0
    context_recall_cases = 0
    fact_found = fact_total = 0
    scope_checked = scope_violations = 0
    citations_expected = citations_total = 0
    reviewed_claims = unsupported_claims = 0
    reviewed_citations = unsupported_citations = 0
    reviewed_unanswerable = correct_abstentions = 0
    details = []
    for case_id, case in cases.items():
        observed = by_id.get(case_id)
        if observed is None:
            continue
        relevant = set(case["relevant_documents"])
        retrieved = observed.get("retrieved_documents")
        recall = None
        if relevant and retrieved is not None:
            recall = len(relevant & set(retrieved)) / len(relevant)
            recall_sum += recall
            recall_cases += 1
        answer = observed.get("answer")
        found = None
        if isinstance(answer, str):
            facts = case.get("expected_facts", [])
            found = sum(fact.casefold() in answer.casefold() for fact in facts)
            fact_found += found
            fact_total += len(facts)
        scope = case.get("mentioned_documents") or case.get("selected_documents")
        context = observed.get("context_documents")
        context_recall = None
        if relevant and context is not None:
            context_recall = len(relevant & set(context)) / len(relevant)
            context_recall_sum += context_recall
            context_recall_cases += 1
        leaked = None
        if scope is not None and context is not None:
            leaked = sorted(set(context) - set(scope))
            scope_checked += 1
            scope_violations += bool(leaked)
        cited = observed.get("source_documents")
        if cited is not None:
            unique = set(cited)
            citations_total += len(unique)
            citations_expected += len(unique & relevant)
        review = observed.get("review") or {}
        for count_key, bad_key in (
            ("claim_count", "unsupported_claim_count"),
            ("citation_count", "unsupported_citation_count"),
        ):
            if (count_key in review) != (bad_key in review):
                raise ValueError(f"{case_id}: review counts must be supplied together.")
            if count_key in review and (
                type(review[count_key]) is not int
                or type(review[bad_key]) is not int
                or not 0 <= review[bad_key] <= review[count_key]
            ):
                raise ValueError(f"{case_id}: invalid review counts.")
        reviewed_claims += review.get("claim_count", 0)
        unsupported_claims += review.get("unsupported_claim_count", 0)
        reviewed_citations += review.get("citation_count", 0)
        unsupported_citations += review.get("unsupported_citation_count", 0)
        if "correct_abstention" in review:
            if case["answerable"] or type(review["correct_abstention"]) is not bool:
                raise ValueError(f"{case_id}: invalid abstention review.")
            reviewed_unanswerable += 1
            correct_abstentions += review["correct_abstention"]
        details.append(
            {
                "id": case_id,
                "retrieval_recall": recall,
                "context_recall": context_recall,
                "expected_fact_markers_found": found,
                "scope_leaks": leaked,
            }
        )
    return {
        "coverage": {
            "observed_cases": len(by_id),
            "total_cases": len(cases),
            "missing_cases": sorted(cases.keys() - by_id.keys()),
        },
        "retrieval": {
            "mean_document_recall": _ratio(recall_sum, recall_cases),
            "answerable_cases_measured": recall_cases,
            "mean_context_document_recall": _ratio(
                context_recall_sum, context_recall_cases
            ),
            "context_cases_measured": context_recall_cases,
        },
        "answer": {
            "expected_fact_marker_recall": _ratio(fact_found, fact_total),
            "fact_markers_measured": fact_total,
            "reviewed_claims": reviewed_claims,
            "unsupported_claim_rate": _ratio(unsupported_claims, reviewed_claims),
            "reviewed_unanswerable_cases": reviewed_unanswerable,
            "correct_abstention_rate": _ratio(
                correct_abstentions, reviewed_unanswerable
            ),
        },
        "citations": {
            "document_precision_against_expected": _ratio(
                citations_expected, citations_total
            ),
            "documents_measured": citations_total,
            "reviewed_citations": reviewed_citations,
            "unsupported_citation_rate": _ratio(
                unsupported_citations, reviewed_citations
            ),
        },
        "scope": {
            "cases_measured": scope_checked,
            "cases_with_leaks": scope_violations,
        },
        "cases": details,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "observations", type=Path, help="JSON array of recorded observations"
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path(__file__).parent / "fixtures" / "rag_evaluation" / "cases.json",
    )
    args = parser.parse_args()
    dataset = json.loads(args.cases.read_text(encoding="utf-8"))
    observations = json.loads(args.observations.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(dataset, observations), indent=2))


if __name__ == "__main__":
    main()
