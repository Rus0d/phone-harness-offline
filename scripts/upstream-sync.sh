#!/bin/sh
# Bring changes from upstream phone-harness into this fork, for review.
#
#   scripts/upstream-sync.sh            report: newer upstream tags, what changed
#   scripts/upstream-sync.sh TAG        apply upstream BASE..TAG to the working tree
#                                       (only files this fork keeps; nothing is committed)
#
# BASE is the tag in ./UPSTREAM. Upstream tags are fetched as upstream/<tag>,
# so they never collide with this repository's own tags. After applying, read
# the diff, run the tests, then write TAG into ./UPSTREAM (CLAUDE.md, "Updating
# from upstream").
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"

URL="https://github.com/phone-harness/phone-harness.git"
git remote get-url upstream >/dev/null 2>&1 || git remote add upstream "$URL"
git fetch --quiet --no-tags upstream \
  'refs/tags/*:refs/tags/upstream/*' '+refs/heads/main:refs/remotes/upstream/main'

BASE=$(tr -d ' \n' < UPSTREAM)
git rev-parse --quiet --verify "refs/tags/upstream/$BASE" >/dev/null || {
  echo "UPSTREAM names $BASE, but upstream has no tag $BASE" >&2; exit 1; }

# Files this fork keeps from upstream. Everything else upstream ships (cloud,
# telemetry, update, remote, transfer, integrations, onboarding...) stays out.
KEPT="src/phone_harness/__init__.py
src/phone_harness/admin.py
src/phone_harness/android.py
src/phone_harness/background.py
src/phone_harness/config.py
src/phone_harness/helpers.py
src/phone_harness/ios.py
src/phone_harness/mirror.py
src/phone_harness/ocr.py
src/phone_harness/run.py
src/phone_harness/term.py
src/phone_harness/transport.py
src/phone_harness/workspace.py
agent-workspace/agent_helpers.py
SKILL.md
setup/ios.md
setup/android.md
tests/test_android.py
tests/test_android_screen_bounds.py
tests/test_backend_contract.py
tests/test_ios_session.py
tests/test_workspace.py"

if [ $# -eq 0 ]; then
  echo "base: $BASE"
  echo "newer upstream tags:"
  # Releases only (no rc/alpha/beta/dev), newer than BASE.
  git tag -l 'upstream/*' --sort=v:refname | sed 's|^upstream/||' \
    | grep -vE '(rc|a|b|dev)[0-9]*$' \
    | awk -v base="$BASE" 'found {print "  " $0} $0 == base {found=1}' \
    | grep . || echo "  (none)"
  echo "upstream main: $(git log -1 --format='%h %cs %s' upstream/main)"
  echo
  echo "Files changed upstream since $BASE (main):"
  git diff --stat "upstream/$BASE" upstream/main | tail -n 40
  echo
  echo "Apply one: scripts/upstream-sync.sh TAG"
  exit 0
fi

TAG=$1
git rev-parse --quiet --verify "refs/tags/upstream/$TAG" >/dev/null || {
  echo "no upstream release tag $TAG (a tag, not a branch: UPSTREAM records versions)" >&2; exit 1; }
if [ -n "$(git status --porcelain)" ]; then
  echo "working tree is not clean; commit or stash first" >&2; exit 1
fi

echo "upstream $BASE..$TAG"
echo
echo "== new upstream files (not applied; decide by hand) =="
git diff --name-only --diff-filter=A "upstream/$BASE" "upstream/$TAG" || true
echo
echo "== network-looking lines added upstream in kept files (review each) =="
# shellcheck disable=SC2086
git diff "upstream/$BASE" "upstream/$TAG" -- $KEPT \
  | grep -nE '^\+.*(urllib|socket|http\.client|requests|httpx|https?://|posthog|telemetry|cloud|remote|transfer|update|webbrowser|Popen|subprocess|exec\(|eval\()' \
  || echo "(none)"
echo
echo "== applying kept files with a three-way merge =="
# shellcheck disable=SC2086
git diff --binary "upstream/$BASE" "upstream/$TAG" -- $KEPT > .upstream.patch
if [ ! -s .upstream.patch ]; then
  echo "nothing changed in kept files"
else
  git apply --3way --whitespace=nowarn .upstream.patch || {
    echo "conflicts: resolve the <<<<<<< markers, then continue" >&2; }
fi
rm -f .upstream.patch
git status --short
echo
echo "Next: review the diff, remove anything that reaches the network, run the"
echo "tests, then: echo $TAG > UPSTREAM"
