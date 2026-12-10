# CLAUDE.md — phone-harness-offline

## What this repository is for

A coding agent drives **the owner's own phone** from their Mac — an iPhone
through iPhone Mirroring, an Android over adb — so apps (first of all the
owner's own, Attuno) can be tested on a real device: tap, type, scroll, read
the screen, make purchases in test accounts.

It is a fork of **phone-harness** —
upstream: https://github.com/phone-harness/phone-harness (MIT), base version in
[`UPSTREAM`](UPSTREAM). The goal of the fork, and the reason it exists:
**nothing leaves the Mac.** Upstream sends telemetry by default (each script's
text and the text read off the phone's screen), rents cloud phones and checks
for updates. All of that is removed here, and a macOS sandbox makes sure
nothing else reaches the network either.

When a request conflicts with that goal, the goal wins: say so and ask.

## Invariants (never break; tests enforce most)

1. **No network code.** No module imports `socket`, `ssl`, `http`, `urllib`,
   `requests`, `httpx`, `asyncio`, `webbrowser`…; no URL in `src/`
   (`tests/test_offline.py::NoNetworkCode`).
2. **Every run is sandboxed.** `run.main()` calls `sandbox.enter()` before
   anything else; it re-executes under `sandbox-exec` and `sandbox_check`
   confirms it. Off macOS, or without `sandbox-exec`, it refuses to run —
   never add an unsandboxed fallback or an opt-out flag/env var.
3. **The profile only gets tighter.** `sandbox.profile()`: deny `network*`;
   an Android run may connect to localhost:5037 (adb) and 27183-27199
   (scrcpy) and bind on localhost, an iPhone run to nothing; no DNS; deny
   `appleevent-send`; deny `process-exec` except named programs (adb/scrcpy
   only on Android). `is_sandboxed()` must recognise *this* profile (network,
   Apple Events and `/usr/bin/true` denied), never just "some sandbox"; under
   another sandbox the run refuses. The re-exec uses `python -P` and drops
   proxy variables. Every new
   exception needs a test in `test_offline.py` proving the internet stays
   closed. Never use `(allow network* (local ip …))`: it opened every socket
   when measured. Never add `/usr/bin/open`, `curl`, `osascript` or a shell to
   the exec list.
4. **No telemetry, cloud, remote control, file upload, self-update, `.env`
   loading.** `telemetry.py`, `cloud.py`, `remote.py`, `transfer.py`,
   `update.py` must not come back (`test_removed_modules_stay_removed`).
5. **Dependencies:** only the pyobjc Apple-framework bindings at runtime, plus
   hatchling/editables to build — all from `requirements.lock` with hashes
   (`uv pip compile … --generate-hashes`). No new runtime dependency without
   the owner's say-so.
6. **Own directories:** `~/.config/phone-harness-offline`,
   `~/.local/state/phone-harness-offline`, `~/.phone-harness-offline`. Never
   read upstream's `~/.config/phone-harness` (its cloud sign-in lives there).
7. **Purchases only in test accounts** — the SKILL.md rule; keep it there.

What the sandbox cannot close is listed in README → "What the sandbox does not
stop". Keep that list honest when something changes.

## Layout

| Path | What |
| --- | --- |
| `src/phone_harness/sandbox.py` | the sandbox: profile, `enter()`, `is_sandboxed()` |
| `src/phone_harness/run.py` | CLI entry (`phone-harness`): sandbox, then the command or the stdin script |
| `ios.py`, `mirror.py`, `background.py`, `ocr.py` | iPhone through iPhone Mirroring (Quartz events, Vision OCR) |
| `android.py` | Android over adb |
| `helpers.py`, `transport.py` | the helpers a script sees; the op vocabulary |
| `SKILL.md` | the agent's instructions; `install.sh --skill` copies it to `~/.claude/skills/phone-harness/` |
| `install.sh`, `requirements.lock` | install into `~/.local/share/phone-harness-offline/venv`, link `~/.local/bin/phone-harness` |
| `scripts/upstream-sync.sh` | pull changes from upstream for review |
| `UPSTREAM` | the upstream release tag this fork is based on |

## Commands

```bash
# tests (no phone needed; the CLI under test really runs in the sandbox)
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock
uv pip install --python .venv/bin/python --no-deps --no-build-isolation -e .
uv pip install --python .venv/bin/python pytest pip
.venv/bin/python -m pytest -q

./install.sh --skill          # reinstall the CLI and the skill after any change
phone-harness doctor ios      # last line must be "running inside the no-network sandbox"
phone-harness doctor android
```

`phone-harness` refuses to run inside another sandbox, so call it from an
unsandboxed shell (in Claude Code: the Bash tool with the sandbox off for that
command).

`python -m pytest` must pass before any commit. After changing `SKILL.md` or
code, reinstall (`./install.sh --skill`) — the installed copy is not editable.

## Updating from upstream ("обнови из оригинала")

The first commit is upstream's tag `0.3.3` byte for byte, so upstream changes
apply with a three-way merge. On that request:

1. `scripts/upstream-sync.sh` — fetches upstream tags as `upstream/<tag>`
   (never mixed with ours), prints newer **release** tags and what changed.
   No newer tag → tell the owner, stop (do not sync from `main`).
2. `scripts/upstream-sync.sh <tag>` on a clean tree — applies only the files
   this fork keeps (list in the script), prints new upstream files (not
   applied) and every added line that looks like network, cloud, telemetry,
   update, subprocess or exec.
3. Review every change against the invariants: drop or rewrite anything that
   reaches the network, the cloud, telemetry or an update; new helpers that
   only work on cloud phones are not taken. New upstream files are read and
   taken only if they are local-only. Resolve conflicts keeping this fork's
   behaviour.
4. Tests pass; `phone-harness doctor` still reports the sandbox. Then write
   the tag into `UPSTREAM`, describe in the commit what was taken and what was
   left out, and report that to the owner.

Never `git merge` upstream branches: our history is not theirs, and a merge
would bring the removed modules back.

## Git

- Commit or push only when the owner asks.
- This repository commits as `Rus0d <19596728+Rus0d@users.noreply.github.com>`
  (local git config) — the repository is public; never the personal address.
- Remote `origin` is github.com/Rus0d/phone-harness-offline; `upstream` is the
  original, fetched only through the sync script.

## Language

The owner writes in Russian; answer in Russian. Code, comments and repository
docs stay in English.
