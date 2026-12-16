# Session: answer generation fix, 2026-12-15

- Branch: `fix/answer-generation` from `8befc8c`. Uncommitted when recorded.
- Requested by: the requester asked for the final-defence artefacts. The fault was found while collecting end-to-end evidence. Implementation by Claude Code (Opus 5.5).
- Problem: OF-38. Every question failed with the real model.
- Tried: output limit of 4000 (2 of 4 failed, 69 to 82 s) and 8000 (1 of 4 failed, 47 to 102 s); no thinking with the old schema order (4 of 4 wrongly "insufficient"); claims first without a check (invented answers to near-miss questions).
- Chosen: claims first, no thinking, then one check call that keeps only statements found in the records and relevant to the question. Cost: a second model call, and the check uses the same small model.
- Files: `pipeline/answer_questions.py`, `tests/test_answer_questions.py`, `tests/test_a_b_contract.py`.
- Validation: see the dated section in [ACCEPTANCE](../../validation/ACCEPTANCE.md).
- Open: review by A; labelled questions; formal decision record if the team accepts the change.
