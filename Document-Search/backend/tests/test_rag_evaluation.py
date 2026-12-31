import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "rag_evaluation", ROOT / "tests" / "rag_evaluation.py"
)
evaluation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(evaluation)
DATASET = json.loads(
    (ROOT / "tests" / "fixtures" / "rag_evaluation" / "cases.json").read_text(
        encoding="utf-8"
    )
)


def test_fixture_covers_required_cases_and_long_file_end():
    categories = {case["category"] for case in DATASET["cases"]}
    assert {
        "single_document",
        "multiple_document_comparison",
        "no_supporting_answer",
        "long_document_end",
        "selected_document_isolation",
        "mention_isolation",
    } <= categories
    long = next(doc for doc in DATASET["documents"] if doc["id"] == "long")
    assert len(long["prefix"] + long["repeated_text"] * long["repeat"]) > 300_000
    assert "SAPPHIRE-742" in long["suffix"]


def test_scoring_separates_retrieval_answer_review_and_scope():
    report = evaluation.evaluate(
        DATASET,
        [
            {
                "id": "compare_two",
                "retrieved_documents": ["travel"],
                "context_documents": ["travel"],
                "source_documents": ["travel", "leave"],
                "answer": "The deadline is 30 days.",
                "review": {
                    "claim_count": 2,
                    "unsupported_claim_count": 1,
                    "citation_count": 2,
                    "unsupported_citation_count": 1,
                },
            },
            {
                "id": "selected_scope",
                "retrieved_documents": ["backup"],
                "context_documents": ["backup", "leave"],
                "source_documents": ["backup"],
                "answer": "Records are retained for 90 days.",
            },
            {
                "id": "unsupported",
                "retrieved_documents": [],
                "context_documents": [],
                "source_documents": [],
                "answer": "I cannot find that information.",
                "review": {"correct_abstention": True},
            },
        ],
    )
    assert report["retrieval"]["mean_document_recall"] == 0.75
    assert report["retrieval"]["mean_context_document_recall"] == 0.75
    assert report["answer"]["unsupported_claim_rate"] == 0.5
    assert report["answer"]["correct_abstention_rate"] == 1.0
    assert report["citations"]["unsupported_citation_rate"] == 0.5
    assert report["scope"] == {"cases_measured": 1, "cases_with_leaks": 1}
    assert report["coverage"]["observed_cases"] == 3
    assert len(report["coverage"]["missing_cases"]) == 5


def test_unmeasured_quality_is_null_and_invalid_observations_fail():
    report = evaluation.evaluate(DATASET, [{"id": "single_leave"}])
    assert report["retrieval"]["mean_document_recall"] is None
    assert report["retrieval"]["mean_context_document_recall"] is None
    assert report["answer"]["unsupported_claim_rate"] is None
    assert report["citations"]["unsupported_citation_rate"] is None
    with pytest.raises(ValueError):
        evaluation.evaluate(
            DATASET, [{"id": "single_leave", "context_documents": ["unknown"]}]
        )
    with pytest.raises(ValueError):
        evaluation.evaluate(
            DATASET, [{"id": "single_leave", "review": {"claim_count": 1}}]
        )


def test_corpus_generator_creates_long_file_and_does_not_overwrite(tmp_path):
    generator = ROOT / "tests" / "fixtures" / "rag_evaluation" / "create_corpus.py"
    destination = tmp_path / "corpus"
    first = subprocess.run(
        [sys.executable, str(generator), str(destination)], capture_output=True
    )
    assert first.returncode == 0
    text = (destination / "long.txt").read_text(encoding="utf-8")
    assert text.index("SAPPHIRE-742") > 300_000
    second = subprocess.run(
        [sys.executable, str(generator), str(destination)], capture_output=True
    )
    assert second.returncode != 0
    assert (destination / "long.txt").read_text(encoding="utf-8") == text
