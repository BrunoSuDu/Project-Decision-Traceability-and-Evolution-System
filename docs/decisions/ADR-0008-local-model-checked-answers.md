# ADR-0008: Answers from a small local model, with a second check

## Summary, 2026-12-15

- **Decision:** a small AI model on our own computer answers questions from approved decisions. A second call checks each statement.
- **Why:** project data stays on our computer. When the model had to think first, it was slow and often failed.
- **Cost:** two model calls per answer. The same small model does the check, so an answer can still be wrong.
- **Current state:** implemented in `develop` at 878a3a0; 13 of 16 development questions were answered as expected. Accepted by the three members on 2026-12-16.

## Record and provenance

- Record status: Accepted on 2026-12-16; Proposed before that.
- Implementation: `pipeline/answer_questions.py` (`a-answer-prompts-v5`), `tests/test_answer_questions.py` and `tests/test_a_b_contract.py`, in `develop` at 878a3a0 (commit 6713674, PR #13).
- Recorded at: 2026-12-15, Europe/London. This record was written after the implementation.
- Decision occurred at: the local model has been used since the first version of the module (PR #10, November 2026); the second check was added on 2026-12-15.
- Proposed by: requester (member B), with an AI assistant implementing the second check and writing this record. The first version of the module was written by member A (PR #10).
- Accepted by and when: Bruno Su Du, Amine Khalfallah and David Fernandes, 2026-12-16. Evidence: Bruno Su Du reported the agreement of all three members in chat; there is no separate written confirmation from each member ([session](../memory/sessions/2026-12-17-decision-acceptance.md)).
- Original sources: [session](../memory/sessions/2026-12-15-answer-generation-fix.md), OF-38 in [OPEN_FINDINGS](../memory/OPEN_FINDINGS.md), [acceptance results](../validation/ACCEPTANCE.md#answer-generation-fix-of-38-and-end-to-end-run-2026-12-15-europelondon).
- Builds on: [ADR-0001](ADR-0001-web-worker-separation.md) and [ADR-0002](ADR-0002-b-review-implementation.md).

## Context and traceability

- Requirements: FR-06 (answer with cited sources, or say that the evidence is not enough) and NFR-04 (stored decisions stay usable when the AI is unavailable).
- The first version worked in all automated tests, because they use a fake model. With the real model every question failed: the model used its whole output limit for thinking and never wrote an answer.
- The model must run on a student laptop. The tested computers have GPUs with 6 GB and 8 GB of memory.

## Alternatives

| Option | Benefits | Costs and risks | Evidence |
| --- | --- | --- | --- |
| **No thinking, statements first, then a second call that checks them (chosen)** | Short answers with sources; wrong statements can be removed | Two model calls; the same small model does the check, so it can also be wrong | 13 of 16 development questions as expected |
| Think before answering, with a larger output limit | One call | Slow and unreliable: with a limit of 4000, 2 of 4 questions failed (69 to 82 s); with 8000, 1 of 4 failed (47 to 102 s) | Tested on 2026-12-15 |
| Statements first, without a check | One fast call | Invented answers to questions that were close to a stored decision | Tested on 2026-12-15 |
| Larger local model | Probably better reasoning | Probably needs more GPU memory than our computers have | Not tested |
| Hosted model | Probably better reasoning; no GPU needed | Project data leaves the computer; needs a paid key and a network connection | Not tested |

## Decision or proposal

1. A local model (`qwen3.5:4b-q4_K_M`, run by Ollama) answers questions. The same model finds the decision proposals. No project data is sent to an outside service.
2. The model receives only approved decisions and their evidence: at most 8 decisions, chosen by words shared with the question.
3. The model writes its statements first, each with the labels of its sources. The program turns the labels into exact source references. A statement without a valid source is removed.
4. A second call compares each remaining statement with the same records. Only a statement that is in the records and answers the question is kept.
5. When no statement is left, the result is "insufficient evidence". When a reply cannot be read, the question fails with a clear error. An unchecked answer is never shown.

## Consequences and limitations

- Answers can still be wrong. In the development check, 1 of 16 answers was invented and 2 were mostly off topic.
- The decisions are chosen by shared words. A question that uses different words can miss the right decision.
- An answer took 3.4 to 23.0 s on one laptop. There is no time requirement.
- We did not compare this model with other models. We know that it runs on our computers, not that it is the best choice. The original reason for choosing it is not recorded.
- The quality of the decision proposals is not measured (FR-03 is partly satisfied).
- Reconsider this decision when a larger model can run, or when wrong answers become a problem for users.

## Validation

- Acceptance link: AC-06 / FR-06 and AC-14 / NFR-04.
- 168 automated tests pass. They check the rules above with a fake model, not the quality of real answers.
- The end-to-end run and the test on a second computer each answered one question correctly with sources. See [acceptance](../validation/ACCEPTANCE.md#final-acceptance-status-2026-12-15-europelondon).
- The 16 development questions were also used while the prompt was changed, so 13 of 16 is not an accuracy result. A separate labelled question set is still needed.
