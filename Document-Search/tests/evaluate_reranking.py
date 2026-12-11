import json
import statistics
import tempfile
import time
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pypdfium2 as pdfium
from opensearchpy import OpenSearch

from app.config import Settings
from app.documents.chunks import embedding_model
from app.documents.index import INDEX_BODY
from app.search.rerank import reranker
from app.search.routes import fuse, keyword_query

project_root = Path(__file__).resolve().parents[1]
root = project_root / "tests" / "fixtures" / "business_corpus"
output_root = project_root / "data"
output_root.mkdir(parents=True, exist_ok=True)
output_dir = Path(tempfile.mkdtemp(prefix="rerank-evaluation-", dir=output_root))
docs = []
for p in sorted(root.iterdir()):
    if p.suffix == ".txt":
        text = p.read_text(encoding="utf-8")
    elif p.suffix == ".pdf":
        d = pdfium.PdfDocument(p)
        text = " ".join(pg.get_textpage().get_text_range() for pg in d)
    elif p.suffix == ".docx":
        with ZipFile(p) as z:
            x = ET.fromstring(z.read("word/document.xml"))
            text = " ".join(t.text or "" for t in x.iter() if t.tag.endswith("}t"))
    else:
        continue
    docs.append((p.name, text))
print("Extracted", len(docs), "documents", flush=True)
model = embedding_model()
vecs = model.encode(
    [v[1] for v in docs], normalize_embeddings=True, prompt="", show_progress_bar=False
)
cross = reranker()
client = OpenSearch(str(Settings().opensearch_url), timeout=30)
name = "phase4-rerank-" + uuid4().hex[:12]
client.indices.create(index=name, body=INDEX_BODY)
try:
    ops = []
    for i, ((title, text), vec) in enumerate(zip(docs, vecs, strict=True)):
        id = str(uuid4())
        cid = id + ":0"
        ops += [
            {"index": {"_id": cid}},
            {
                "document_id": id,
                "chunk_id": cid,
                "title": title,
                "format": title.split(".")[-1],
                "ordinal": 0,
                "text": text,
                "page_start": 1 if title.endswith(".pdf") else None,
                "page_end": 1 if title.endswith(".pdf") else None,
                "char_start": None,
                "char_end": None,
                "source_refs": [],
                "embedding": vec.tolist(),
            },
        ]
    result = client.bulk(index=name, body=ops, params={"refresh": "true"})
    assert not result["errors"]
    for split in ["calibration", "validation"]:
        cases = json.loads((root / (split + ".json")).read_text())
        summary = []
        for num, case in enumerate(cases, 1):
            q = case["query"]
            start = time.perf_counter()
            k = client.search(
                index=name,
                body={
                    "size": 30,
                    "_source": ["title", "text"],
                    "query": keyword_query(q),
                },
            )["hits"]["hits"]
            v = model.encode(
                "Represent this sentence for searching relevant passages: " + q,
                normalize_embeddings=True,
                prompt="",
            ).tolist()
            s = client.search(
                index=name,
                body={
                    "size": 30,
                    "_source": ["title", "text"],
                    "min_score": 0.76,
                    "query": {"knn": {"embedding": {"vector": v, "k": 30}}},
                },
            )["hits"]["hits"]
            ranking = fuse([k, s])
            baseline = [h["_source"]["title"] for h in ranking]
            ms = (time.perf_counter() - start) * 1000
            t = time.perf_counter()
            scored = (
                cross.predict(
                    [(q, h["_source"]["text"]) for h in ranking[:10]],
                    show_progress_bar=False,
                ).tolist()
                if ranking
                else []
            )
            reranked = [
                h["_source"]["title"]
                for _, h in sorted(zip(scored, ranking[:10]), key=lambda x: -x[0])
            ] + [h["_source"]["title"] for h in ranking[10:]]
            rerank_ms = (time.perf_counter() - t) * 1000
            summary.append(
                {
                    "query": q,
                    "relevant": case["relevant"],
                    "baseline": baseline,
                    "reranked": reranked,
                    "baseline_ms": round(ms, 2),
                    "rerank_ms": round(rerank_ms, 2),
                    "top_scores": sorted(scored, reverse=True)[:3],
                }
            )
            print(split, num, "/", len(cases), flush=True)
        (output_dir / (split + "-rerank-results.json")).write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        for variant in ["baseline", "reranked"]:
            pos = [x for x in summary if x["relevant"]]
            neg = [x for x in summary if not x["relevant"]]
            def rank(x):
                return next(
                    (i + 1 for i, n in enumerate(x[variant]) if n in x["relevant"]),
                    None,
                )
            print(
                "METRICS",
                split,
                variant,
                "top1",
                sum(rank(x) == 1 for x in pos),
                "top3",
                sum(bool(rank(x) and rank(x) <= 3) for x in pos),
                "recall",
                sum(bool(rank(x)) for x in pos),
                "/",
                len(pos),
                "empty_negative",
                sum(not x[variant] for x in neg),
                "/",
                len(neg),
                "median_retrieval_ms",
                round(statistics.median(x["baseline_ms"] for x in summary), 1),
                "median_rerank_ms",
                round(statistics.median(x["rerank_ms"] for x in summary), 1),
                flush=True,
            )
finally:
    client.indices.delete(index=name)
    client.close()
    print("Deleted temporary index", flush=True)
    print("Evaluation results:", output_dir, flush=True)
