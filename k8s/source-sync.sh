#!/bin/sh
# Kubernetes source mode: keep a bare, single-branch copy of the configured source for the worker.
#   source-sync.sh clone   one-time clone (init container), skipped if the copy already exists
#   source-sync.sh fetch   fetch the branch every SOURCE_FETCH_SECONDS (sidecar)
# Read-only towards the source (C-02): only clone and fetch are used. The optional token is read
# from SOURCE_GIT_TOKEN by a credential helper at call time; it is never written to the remote
# URL, the repository configuration or the log. This script does not print the URL; Git's own
# error messages may name it, never the token.
#
# The fetch refspec is forced (+): if the source branch is rewritten (force-push), the copy follows
# it, as a fresh clone would, and a warning is logged. Rewritten commits are new units for the
# worker (see the runbook).
set -eu
: "${SOURCE_REPO_PATH:?Set SOURCE_REPO_PATH}" "${SOURCE_GIT_URL:?Set SOURCE_GIT_URL}" "${SOURCE_BRANCH:?Set SOURCE_BRANCH}"
REPO="$SOURCE_REPO_PATH"
REF="refs/heads/$SOURCE_BRANCH"
INTERVAL="${SOURCE_FETCH_SECONDS:-60}"

case "$INTERVAL" in
  ''|*[!0-9]*) echo "source-sync: SOURCE_FETCH_SECONDS must be a positive whole number" >&2; exit 2 ;;
esac
# Written as "not -ge 1": 00 is false, and a number too large for the shell makes [ fail; both reject.
if ! [ "$INTERVAL" -ge 1 ] 2>/dev/null; then
  echo "source-sync: SOURCE_FETCH_SECONDS must be a positive whole number" >&2; exit 2
fi
case "$REPO" in
  *//*|*/|*/.|*/..|*/./*|*/../*)
    echo "source-sync: SOURCE_REPO_PATH must be a normalised path inside the source volume" >&2; exit 2 ;;
  /*/?*) ;;  # a directory inside a volume, e.g. /source/repo.git; never / or a volume root
  *) echo "source-sync: SOURCE_REPO_PATH must be a directory inside the source volume" >&2; exit 2 ;;
esac

# gc.auto=0: never repack or prune while the worker reads the copy.
# lowSpeed*: a stalled transfer fails after 60 s instead of hanging silently.
git_auth() {
  if [ -n "${SOURCE_GIT_TOKEN:-}" ]; then
    git -c gc.auto=0 -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 -c credential.helper= \
        -c 'credential.helper=!f() { [ "$1" = get ] || return 0; printf "username=x-access-token\npassword=%s\n" "$SOURCE_GIT_TOKEN"; }; f' \
        "$@"
  else
    git -c gc.auto=0 -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 -c credential.helper= "$@"
  fi
}

head_of() { git -C "$REPO" rev-parse --verify --quiet "$REF" 2>/dev/null || echo none; }  # full id
short() { printf '%.12s' "$1"; }  # for log lines only

case "${1:-}" in
  clone)
    if git -C "$REPO" rev-parse --verify --quiet "$REF" >/dev/null 2>&1; then
      echo "source-sync: existing copy of $SOURCE_BRANCH at $(short "$(head_of)")"
    else
      rm -rf "$REPO"
      GIT_TERMINAL_PROMPT=0 git_auth clone --quiet --bare --single-branch --branch "$SOURCE_BRANCH" \
        "$SOURCE_GIT_URL" "$REPO"
      echo "source-sync: cloned $SOURCE_BRANCH at $(short "$(head_of)")"
    fi
    ;;
  fetch)
    echo "source-sync: fetching $SOURCE_BRANCH every ${INTERVAL}s"
    # As PID 1 this shell ignores SIGTERM unless it traps it, and sh runs a trap only after the
    # current foreground command ends. Sleeping in the background and waiting lets a stop
    # request end the loop at once instead of after the 60 s grace period. During a fetch the
    # trap runs when git returns. The trap never fails, so the container always exits with 0.
    sleep_pid=""
    trap '[ -z "$sleep_pid" ] || kill "$sleep_pid" 2>/dev/null || true; exit 0' TERM INT
    while true; do
      sleep "$INTERVAL" &
      sleep_pid=$!
      wait "$sleep_pid" || true
      sleep_pid=""
      before=$(head_of)
      if GIT_TERMINAL_PROMPT=0 git_auth -C "$REPO" fetch --quiet origin "+$REF:$REF"; then
        after=$(head_of)
        if [ "$before" != "$after" ]; then
          # Full ids, because a short one could become ambiguous after the fetch. --is-ancestor
          # exits 0 for a fast-forward and 1 for a rewrite; anything else means it could not tell.
          rc=0
          [ "$before" = none ] || git -C "$REPO" merge-base --is-ancestor "$before" "$after" 2>/dev/null || rc=$?
          case "$rc" in
            0) echo "source-sync: $SOURCE_BRANCH moved $(short "$before") -> $(short "$after")" ;;
            1) echo "source-sync: WARNING: $SOURCE_BRANCH was rewritten (force-push): $(short "$before") is not an ancestor of $(short "$after"); the rewritten commits will be analysed as new units" >&2 ;;
            *) echo "source-sync: WARNING: $SOURCE_BRANCH moved $(short "$before") -> $(short "$after"); could not check for a rewrite (git merge-base exit $rc)" >&2 ;;
          esac
        fi
      else
        echo "source-sync: fetch failed; the worker keeps reading $(short "$before")" >&2
      fi
    done
    ;;
  *)
    echo "usage: source-sync.sh clone|fetch" >&2
    exit 2
    ;;
esac
