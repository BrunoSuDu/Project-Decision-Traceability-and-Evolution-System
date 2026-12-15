# Session: 2026-12-15, page layout and navigation

## Attribution and scope

- Session ID: unavailable. Recorded: 2026-12-15, Europe/London.
- Requester: unconfirmed in chat; the GitHub CLI login on this machine is BrunoSuDu, which does not establish a team role.
- Contributors / assistant: Claude Code (Opus 5.5) designed, implemented and checked at the requester's direction.
- Objective: improve the interface and its navigation without a large redesign. Main complaint: pages need constant scrolling and returning to the top is awkward.
- Exclusions: no API, database, analysis or review-rule change. The requester later authorized the local commit, the merge into `integration/final-demo` and the update of the local demo. Push and PR were not authorized.

## Baseline

Worktree `D:\Desktop\IACD\Project-Decision-Traceability-ui`, branch `feat/ui-navigation`, created from `feat/document-import` at b46321c. A disposable PostgreSQL container held a copy of the demo database; test approvals and rejections were made only in that copy.

Page height divided by window height, 1440 x 800, 27 real candidates (8 approved in the copy):

| Page | Before | After |
| --- | --- | --- |
| Review | 4.7 | 1.0 |
| History | 5.1 | 1.0 |
| Timeline | 4.3 | 1.0 |
| Tasks | 2.6 | 1.0 |
| Questions | 1.0 | 1.0 |

On Review the action buttons were 3,638 px down the page. The main cause was the evidence column: one candidate has 57 evidence items, all shown open. At 390 x 844 Review went from 5.9 to 3.0 screens.

## Changes

The requester reviewed three versions: the first removed the page scrolling; the second enlarged the text; they then found the pages too busy ("too many words, do not know where to look"), and the third removes and groups content. The list below describes the result.

- Windows of at least 761 x 560: the page stays still; the list, record, evidence, task list, task detail and answer scroll separately. Smaller windows scroll the page, with the review buttons fixed at the bottom and a Top button.
- A record opens as text to read: title, what changed, why. Edit opens the form; Cancel asks before discarding text. Saving, approval, rejection and conflict handling are unchanged.
- The original AI proposal, review log, provenance and model output are together in one closed section below the text. Text added or changed by a person is labelled in the reading view; a missing reason reads "Not documented in the source".
- Candidate cards show the title and source date. All 25 cards on the first page had the same repository and revision, so these moved to the record's provenance; the repository returns when a list has more than one, and the state when a list mixes states.
- Removed as duplicates: the top bar, the totals bar (the counts are now in the list tabs and the history heading), page descriptions and the footer. The declared demo identity stays visible.
- Evidence items collapse. The first is open; all are open when there are at most two. Expand all / Collapse all and Top are in the column header.
- Previous / next record buttons; Review next proposal after a decision in the pending list.
- Timeline: Map and Records are alternatives; Open record leads from the selected decision to its evidence. The statement that commit time may differ from the decision date stays visible above the map.
- Tasks: one sentence states the coverage, followed by five facts. Exact revisions and identifiers are in closed sections; coverage notices, such as a selected document that could not be imported, are shown openly; only the standing note on how pending reviews are counted is in a closed section.
- Four text sizes replace the previous mixture: 27 px for a record title, 16.5 for reading, 14.5 for controls, 13 for secondary text.
- `app.css` was rewritten with one rule per line; unused rules were removed.

## Validation

- `scripts/verify_review_browser.py` and `scripts/verify_workspace_browser.py` passed, with new checks for page height at three window sizes, visible review buttons, expand/collapse, Top, the Edit step, record stepping with unsaved text, the next proposal and the map/records switch. No JavaScript errors.
- Unit tests on SQLite: 161 run, 4 skipped (PostgreSQL-only), no failures. No Python application code changed, so the PostgreSQL suite was not rerun.
- Checked in headless Chrome only. Other browsers and a projector were not tested.

## Open

- Not reviewed by a teammate. Not pushed.
- Merge and demo results are recorded in PROJECT_STATE on `integration/final-demo`.

## Later the same day: earlier layout restored

- After seeing both versions, the requester preferred the layout from before the simplification, with better typography. The reading view, the Edit step, the single-sentence task page and the removal of the top bar and totals bar described above no longer apply.
- Kept: one-screen columns, visible review buttons, collapsible evidence, record stepping, Review next proposal, and the Map / Records switch.
- Typography: one scale in `rem` replaces many pixel sizes. Text to read or write is 16 px, titles 26 px, controls about 15 px, details about 13.5 px; from a window width of 1750 px everything grows by 9%. Uppercase spaced labels became plain headings, and labels are muted while their values use the main ink.
- Candidate cards show the source date; the repository is named only when a list mixes repositories. Evidence headers show the file name with its folder on the right.
- Both browser check scripts passed without JavaScript errors. Viewed at 2050 x 1010, 1440 x 800, 1366 x 650 and 390 x 844 in headless Chrome. No Python application code changed.
- `integration/final-demo` had already merged the simplified version locally. The requester then authorized the commit and local merge of this version and the update of the local demo. Push and PR were not authorized.
