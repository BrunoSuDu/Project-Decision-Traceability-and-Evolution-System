# Open findings

Checkpoint: 2026-10-23, Europe/London. Owners are unassigned unless explicitly confirmed. A proposed next action is not completed work.

| ID | Finding | Status | Next evidence / owner |
| --- | --- | --- | --- |
| OF-01 | The workbook Architecture sheet still has pending drawing paths | Open; three Markdown view drafts now exist | Team review, then an authorized workbook update; unassigned |
| OF-02 | Both initial commits were published and integrated through PR #1 at a8b4d58 | Resolved under the user's explicit initialization-only review exception | Normal teammate review remains required for later PRs; see the session backfill |
| OF-03 | develop was published, configured with origin/develop and synchronized to the PR #1 merge | Resolved at the verified merge checkpoint | No further remote action performed during work-plan authoring |
| OF-04 | Four useful files were reused from local origin/bosscat; branch/team ownership is unconfirmed | Reuse authorized in current chat; integration limited to four files | Confirm attribution/team ownership before team-level acceptance; unassigned |
| OF-05 | Product implementation beyond initial Git extraction is absent | Open | Incremental implementation and requirement-linked evidence; unassigned |
| OF-06 | The PoC demonstration repository/branch is not selected in the available package | Open | Named small repository, branch, snapshot and representative history; unassigned |
| OF-07 | Extractor uses first-parent diffs; path-based lifecycle observations do not follow every rename/branch relationship | Known limitation | Assess against demonstration history; never infer a reversal or reason from file removal alone; unassigned |
| OF-08 | Dockerfile exists but image build, container operation and read-only source mount were not checked | Unverified | Authorized build/runtime checks and recorded environment; unassigned |
| OF-09 | GitHub review protections and CI enforcement are not established by Markdown policy | Unverified | Fresh service evidence and authorized configuration; unassigned |
| OF-10 | ADR-0001 rationale is a new proposal explaining an existing workbook structure | Proposed | Team decision with actual reviewer/date and alternatives; unassigned |
| OF-11 | Text-document/discussion ingestion, grouping and provenance need implementation | Open; FR-01/FR-02/NFR-05 | Source IDs, exact revisions, explicit grouping and missing-source cases; unassigned |
| OF-12 | Requester identity and wider team adoption were not explicitly confirmed in this chat | Unconfirmed | Confirm names/approvers when recording their contributions; unassigned |
| A-OF-01 | Demonstration source proposed by member A (BossCat9099): `git-CI-tutorial-LAIA`, main, 15 commits, HEAD 0c2d008, kept locally and git-ignored. It has no explicit PR/issue references, so FR-02 grouping is shown on it only through the single-commit fallback | Proposed; supersedes the "not selected" part of OF-06 once B/C confirm | B/C confirmation; an explicit-reference case may need another source or fixtures |
| A-OF-02 | A's builder output has not been validated with B's actual pydantic `AnalysisInput` models; `b-canonical-json-v1` is reimplemented by A and still provisional | Open | Validate when B's code reaches develop or in an authorized environment with pydantic; A/B/C key-vector decision |
| A-OF-03 | A bare `#N` in prose is taken as an explicit reference (a false-positive risk); `owner/repo#N` matches `#N` only when `--github-repo` is supplied | Known limitation | Reviewer sees the captured references; revisit if the demonstration source uses issue references |
| A-OF-04 | `qwen3.5:4b-q4_K_M` is 3.3 GB against 4096 MiB of VRAM on A's GTX 1650 Max-Q; the KV cache at num_ctx 8192, and an embedding model loaded alongside, may force part of it onto the CPU | Measured 2026-10-25: 65% GPU / 35% CPU split, peak 2869 MiB VRAM, 327 s for 15 units (README table). With an embedding model loaded as well: unmeasured | Measure again when similarity grouping adds the embedding model; consider a smaller num_ctx; member A |
| A-OF-05 | Ollama's embeddinggemma-2 page lists a 256K context; Unsloth's model page says 8,192 tokens | Unresolved | Check the model metadata after an approved pull (`ollama show`); member A |
| A-OF-06 | The analysis grounding check proves a quoted reason exists in the cited text, not that it is a reason | Known limitation | Prompt wording plus human review; evaluate on the real cases; member A |
| A-OF-07 | The first real run (qwen3.5:4b-q4_K_M, a-prompts-v1) proposed 1 candidate in 15 change sets. It missed the GitHub Actions workflow (#2) and the model add/remove (#5/#6). It invented no reason, and the one candidate's reason is correctly unknown, but it cites only the commit message | Open: recall looks low | Compare with A's manual ground truth; tune the prompt (a-prompts-v2) and re-run; member A |
| A-OF-07a | 2026-10-25 addendum to A-OF-07: a ground-truth template and `pipeline/score_analysis.py` now exist | Open | A writes the ground truth in `docs/validation/ground_truth/`, then scores before and after any change; member A |
| A-OF-09 | With one commit per change set (the only grouping available on the demonstration repository), #5 8af5228 (adds `app/data/model.pkl`) and #6 e098b17 (removes it) are analysed separately. The model never sees them together, so prompt tuning alone cannot find that reversal | Open; recorded at the requester's direction | Grouping is the bigger lever: a strategy that groups related commits (e.g. similarity, or the same path added then deleted) without inferring a reason. The scorer marks such a decision `partial` when it is found from only one of its commits; member A |
| A-OF-08 | The compose setup was verified only on Linux with the nvidia profile and the test service; the cpu/amd profiles and Windows/macOS Docker Desktop were not run | Unverified | A teammate runs the PowerShell instructions; member A to coordinate |
| OF-13 | The detailed Portuguese work plan uses A/B/C placeholders; names, availability, dates, source selection and final contracts are not confirmed | Proposed allocation | Team to complete M0 in the [work plan](../planning/PLANO_TRABALHO_EQUIPA_PT.md) |

## Resolved in the setup

- OF-R01: Git quoted Unicode paths instead of retaining the original file name. Reproduced by an acceptance test; fixed with NUL-delimited name/status output and parsing. All seven extractor checks passed afterward. See the [session](sessions/2026-10-23-collaboration-setup.md). This closure concerns the tested Unicode case, not all possible path encodings or operating systems.

Member-prefixed IDs (A-OF-nn) avoid clashes with findings numbered on other task branches (origin/feat/b-review-flow uses OF-14 to OF-22). Append new findings and closure evidence as work proceeds. Retain old records through session/decision history rather than claiming planned remediation has occurred.
