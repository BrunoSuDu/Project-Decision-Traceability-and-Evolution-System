# Project memory and handoff

These rules implement the shared context approach in [AGENTS.md](../AGENTS.md). Current user scope governs every action. Read-only requests do not authorize memory writes.

## What to retain

Keep the meaningful history: request/scope, contributor, decisions, alternatives, changed files, verification, failures, open questions and next steps. Use one session file per work session or distinct task.

Use sessions/YYYY-MM-DD-member-topic.md under [memory](memory/PROJECT_STATE.md). Distinct member/session suffixes reduce concurrent editing conflicts. The bootstrap record uses an unconfirmed requester label because no identifying name/username was explicitly confirmed in chat.

Full prompts, replies and tool transcripts are optional. Preserve verbatim text only when available and relevant or expressly requested; label summaries as summaries. Never record hidden reasoning or private system/developer instructions.

## During authorized write work

1. Read current state and related sessions/decisions; verify the actual branch, HEAD, differences, untracked files and relevant index flags.
2. Record the requesting user as confirmed or unconfirmed, allowed actions, source material and baseline. Do not infer identity from the workstation, Git author or repository owner.
3. Record meaningful actions and results. Distinguish intended, attempted, failed, completed and verified actions. Group routine reads/checks rather than logging every token or recursively logging log writes.
4. Update current state, findings and affected decisions with actual evidence. Keep the requirement/responsibility/view/decision/verification links.
5. Before handoff record verification, remaining work and actual Git status. A file existing is not implementation or deployment proof.

During read-only work keep observations in chat. A later authorized write session may backfill a clearly labelled summary with the original time marked unknown if necessary.

## Status, time and attribution

| Field | Meaning |
| --- | --- |
| Proposed | A suggestion awaiting the relevant review/decision |
| Accepted | An explicit decision with approver and evidence recorded |
| Implemented | Present in an identified revision or specifically identified working tree |
| Verified | An actual check with command/procedure, environment, result and version |
| Rejected / superseded | A preserved earlier option with the later decision linked |

Architecture-review acceptance and application candidate-review status are different processes; name the process when recording a status.

Use Europe/London for project recording dates, with ISO 8601 time and offset when known. Retain each source's original timezone/time. Keep occurred_at, recorded_at, source commit time, analysis time and human review time distinct. Never use filesystem mtime as a chat timestamp. Unknown values remain unknown.

Attribute work to the person or assistant that actually did it. User authorization is not proof that the user wrote code. Git metadata does not establish all team contributions or a verified account identity.

## Storage and append-only history

- [PROJECT_STATE.md](memory/PROJECT_STATE.md) is a replaceable dated handoff summary; link to the supporting sessions and source versions.
- [OPEN_FINDINGS.md](memory/OPEN_FINDINGS.md) tracks gaps, owners, status and closure evidence.
- Session histories are append-only once recorded. Append corrections and review outcomes with their relationship to earlier entries.
- Use the [session template](memory/sessions/TEMPLATE.md) and [decision template](decisions/TEMPLATE.md). Templates are not historical evidence.
- Keep original documents and exports intact unless their modification is requested. Link sources with relative paths and explicit revisions where possible.
- Put credentials and sensitive values outside records and Git. Redact any authorized transcript before storing it.

For concurrent changes reread the tail before appending, use unique IDs and retain both contributors' entries on conflict. Add a reconciliation entry rather than silently choosing one history. A session index is optional until volume warrants it.

## Git and checkpoints

Before authorized Git mutations inspect the current checkout. Preserve staged, untracked and flagged work. origin/* describes a local snapshot; remote PR status, CI outcomes and deployments require their own fresh evidence.

A useful checkpoint records time, scope, branch, HEAD, changes, relevant source hashes and verification. Restrict hashing to relevant non-secret sources; exclude .git, dependencies, runtime outputs and generated snapshots. Do not hash a log into itself or generate recursively dependent manifests.

Before an authorized commit, make records current and review only the proposed paths. Commit, push, PR and merge permissions remain distinct. Never commit just to save a log. After a successful approved commit/push, report actual hashes and outcomes in chat; backfill them at the next authorized write session rather than making an extra commit. Mark deferred outcomes explicitly. A read-only follow-up still does not authorize backfill writes.

Fetch/pull/merge do not automatically consolidate every branch. Reconcile relevant incoming records deliberately, preserving attribution and uncertainty.

## Use as evidence for the product

Original discussions, authored decision records and Git revisions can be selected as evidence with source IDs and revision/time coverage. A newly written rationale is a new source, not proof of why an old commit occurred.

Generated candidate decisions, application answers, refreshed memory summaries and internal execution logs are excluded from new source ingestion by default. Any intentional use needs explicit provenance and citation boundaries. Preserve original AI content and human edits separately; approval never changes their origin.

No continuous watcher, automatic chat capture, cross-provider synchronization or external write service is established by these documents.
