# Source Contribution Percentages - Summary

## Root Causes Identified
The feature was implemented to address user demand for transparency in how the AI chat attributes answers to source documents. The root cause was that the system previously had no mechanism to calculate or display contribution percentages - answers cited sources via `[S1]`, `[S2]` markers but users had no way to know which documents contributed most to the answer.

## Files Modified

### Backend (`backend/app/chat/routes.py:462-543`)
- **`calculate_source_contributions(answer_text, sources)`** - New function that parses `[S#]` citations from the answer, maps them to source dicts, groups cited chunks by `document_id`, sums their `relevance_score` as evidence weight, and normalizes to percentages (total weight / grand total * 100). Falls back to equal distribution if total weight is 0.
- **`_set_message_attribution(assistant, content, sources)`** - Updated to call `calculate_source_contributions` and populate `source["contribution_percentage"]` on each source dict, plus set `assistant.total_contribution` and `assistant.attribution_status` for the API response.

### Frontend (`frontend/src/features/chat/ChatPage.tsx:1647-1676,1775-1781`)
- **Source type** (`line 19`) - Added `contribution_percentage: number | null` field
- **Chip labels** (`lines 1647-1649`) - Display `source_identifier + " · " + document_name + " · " + pct + "%"` when percentage is available
- **Attribution status** (`lines 1775-1781`) - Shows `message.attribution_status` when available (e.g., "available" or "unavailable")

### Test Schema (`backend/tests/test_chat_schemas.py:56-84`)
- **`test_chat_response_schemas_serialize_orm_relationships`** - Validates that `SourceView` correctly serializes source fields including `contribution_percentage`

## Key Implementation Details
The `calculate_source_contributions` methodology follows an evidence-weighted approach: (1) parse `[S#]` citations from the generated answer, (2) map each citation to its source index (S1→index 0, S2→index 1), (3) group cited chunks by `document_id` and sum their `relevance_score` as evidence weight, (4) normalize each document's total weight to a percentage of the grand total, (5) fall back to equal distribution among cited documents if total weight is 0, and (6) return `"unavailable"` status when no citations are found or mapping fails. The UI displays each source's contribution percentage on small MUI Chips next to the document name, and shows the overall attribution status ("available"/"unavailable") below the source section.

## Test Results
All 82 existing backend tests pass. The schema test `test_chat_response_schemas_serialize_orm_relationships` validates that contribution percentages are correctly serialized in API responses. No existing tests were broken by the changes.

## Known Limitations
- Contribution percentages only apply when the answer contains `[S#]` citations; uncited answers show "unavailable" status with no percentages
- The methodology uses `relevance_score` from retrieval results, not LLM-generated relevance - results with low/zero scores may get equal distribution fallback
- Percentages are rounded to 1 decimal place; small contribution differences may round to the same value
- If the LLM produces citations referencing source indices that don't exist in the sources list, attribution is marked "unavailable"