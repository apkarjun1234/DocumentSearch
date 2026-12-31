# RAG evaluation fixtures

This synthetic dataset is separate from user documents. It covers single- and multiple-document questions, an unanswerable question, an end-of-long-file fact, selected-document scope and @mention scope. It is a regression fixture, not a representative measurement of production quality.

Use an **isolated DocuVault environment** with its own database, storage and OpenSearch index; do not upload these fixtures to a real user library. To generate the fixture documents in a new directory, run from the repository root:

```powershell
uv run --directory backend python ..\tests\fixtures\rag_evaluation\create_corpus.py C:\Temp\docuvault-rag-fixtures
```

The destination must not exist. The long file is generated from the repeated text and suffix in `cases.json`. Upload the files to the isolated environment, wait until they are Ready, and run each case in a new conversation. Select or mention only the documents specified in the case. The chat retrieval event's `sources` represent passages sent to the model; record their IDs as `context_documents`. Record final response source documents separately. Only provide `retrieved_documents` when instrumenting the raw `_execute_rag_search` result with the same effective scope and query; the public search page is unscoped and is not equivalent for scoped chat. If raw retrieval is unavailable, omit that field. Map actual document IDs or unique filenames back to fixture IDs; never infer a source from the answer text alone.

Save observations as a JSON array. Omit fields that were not measured; an empty array means measured and none were found. Example:

```json
[
  {
    "id": "single_leave",
    "retrieved_documents": ["leave"],
    "context_documents": ["leave"],
    "source_documents": ["leave"],
    "answer": "Employees receive 18 paid leave days each year.",
    "review": {
      "claim_count": 1,
      "unsupported_claim_count": 0,
      "citation_count": 1,
      "unsupported_citation_count": 0
    }
  }
]
```

For unanswerable cases, a reviewer may add `"correct_abstention": true` or `false` inside `review`. Review each factual claim against the retrieved passage and each citation against its source; an automated text match does not prove entailment. Both counts in each review pair must be supplied together. If a field is not reviewed, leave it out.

Score the observations without accessing any services:

```powershell
uv run --directory backend python ..\tests\rag_evaluation.py C:\Temp\observations.json
```

The report separates raw document retrieval recall and post-filter context recall from answer fact-marker recall, human-reviewed unsupported-claim and citation rates, and scoped-context leakage. Expected-fact marker matching is a smoke check only; it can miss paraphrases and cannot prove correctness. Document-level citation precision compares cited fixture IDs against expected IDs; it does not replace claim-level human review. Null rates indicate that nothing was measured. Missing cases are listed explicitly. Do not treat simulated or manually invented observations as a live model evaluation.

Existing automated tests cover streaming disconnects, cancellation, retry and regeneration. Run `uv run python -m pytest -q` from `backend` as well as this separate evaluation; the scorer does not test streaming.
