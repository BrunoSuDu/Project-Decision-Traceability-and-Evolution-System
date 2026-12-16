# Session: 2026-12-16, setup from a ZIP file

## Attribution and scope

- Session ID: unavailable.
- Recorded at, timezone: 2026-12-16, Europe/London.
- Requester: the GitHub account in use is BrunoSuDu (member B).
- Contributors / assistant: an AI assistant wrote the changes and ran the checks at the requester's direction.
- User objective and allowed actions: the teacher made the source code a required part of the submission (Git URL or ZIP, with a README that explains setup and use). The requester chose ZIP and approved changing the README and the example settings, testing them with Docker, and opening a pull request into `develop`.
- Explicit exclusions: no change to application code; the demonstration system `iacd-demo` was not touched.
- Requirement: NFR-07.

## Problem found

The README steps failed for a new user. A new clone has only `main`, but `.env.example` selected a local `develop` branch. A ZIP file has no Git history, but `.env.example` selected the project folder itself as the source (`SOURCE_REPO=.`).

## Changes

- `samples/parcel-tracker.bundle`: a Git bundle with 8 synthetic commits and an invented author. It gives a ZIP copy something to analyse.
- `.env.example`: selects the sample repository, branch `main`.
- `README.md`: new quick start for Windows, Linux and macOS, with three options (NVIDIA, CPU only, no model), and the steps for using another repository.
- `.gitignore`, `.dockerignore`, `.gitattributes` and three runbooks: matching changes.

Alternative not chosen: adding the `.git` folder to the ZIP. It would include the members' e-mail addresses from the commit history.

## Validation and handoff

Each option started from its own unpacked ZIP on Windows 11 (Docker 27.3.1). The commands were those of the README, with two differences: a separate Compose project name, and web port 8010 because 8000 was in use. The Docker layers and the model were already downloaded, so download time was not tested. The image was built once, for the first option.

| Check | Result |
| --- | --- |
| Option A, NVIDIA RTX 3070 Ti Laptop, real model | 7 of 7 units in 165 s, 6 proposals; stop and start kept the data |
| Review and question (through the API) | One proposal approved; it appeared in the timeline; the example question was answered with 2 sources in 9.9 s |
| New commit | Detected after 44 s; 1 commit read, 7 units reused; the empty commit gave no proposal |
| Option B, CPU only (Intel i7-12700H), real model | 7 of 7 units in 396 s, 6 proposals |
| Option C, no model | 7 of 7 units, synthetic proposals |
| Another repository, set in `.env` | 2 of 2 units; the earlier records stayed |
| Automated tests, SQLite | 198 run, 0 failed, 4 skipped |

Not checked: Linux and macOS commands, a computer without any earlier download, and a start by another member from the ZIP.

Open: the folder cannot be chosen in the web page. This follows C-01 (one preselected repository); the worker container sees only the folder mounted at start.
