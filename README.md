# phone-harness-offline

Let a coding agent (Claude Code, Codex, ...) drive **your own phone** from your
Mac: an iPhone through Apple's iPhone Mirroring window, or an Android over adb.
It opens apps, taps, types, scrolls and reads the screen.

This is a copy of [phone-harness](https://github.com/phone-harness/phone-harness)
0.3.3 (MIT) with everything that talks to the outside world removed, and a
macOS sandbox that makes sure nothing else does.

```bash
phone-harness <<'PY'
ensure_device()
open_app("Settings")
print([o["text"] for o in screen()][:10])
PY
```

## What was removed

| Upstream | Here |
| --- | --- |
| Telemetry to PostHog on by default: every script's text, the last 20 000 characters of its output (the text read off your phone's screen), the helper calls, which agent ran it, an install id | removed (`telemetry.py`) |
| Phone Harness Cloud: rented Android and iPhone, sign-in, `cloud` command, HTTPS control of cloud phones, file upload | removed (`cloud.py`, `remote.py`, `transfer.py`) |
| Daily update check against PyPI and `phone-harness update` | removed (`update.py`) |
| `.env` files read into the environment at import | removed |
| Hermes and OpenClaw plugins, pricing copy, PyPI publishing | removed |
| Config and state in `~/.config/phone-harness`, `~/.phone-harness` | own directories (`phone-harness-offline`), so upstream's cloud sign-in and telemetry id are never read |

What stays is the part that drives the phone: `ios.py`, `mirror.py`,
`background.py`, `ocr.py`, `android.py`, `helpers.py` and the CLI around them.
The first commit of this repository is upstream 0.3.3 unchanged, so
`git diff <first commit> HEAD` shows every change.

## The sandbox

Every `phone-harness` command re-executes itself under `sandbox-exec` before
doing anything (`src/phone_harness/sandbox.py`), then confirms that this
profile — not just any sandbox — applies (`sandbox_check` reports network and
Apple Events denied, and an unlisted program fails to start). It refuses to
run where it cannot: off macOS, or inside another sandbox, which macOS will
not stack this profile on. Inside:

- **No network.** An iPhone run reaches nothing at all. An Android run reaches
  only the adb server (localhost:5037) and scrcpy's tunnel
  (localhost:27183-27199) — not any other local port, so a local proxy is no
  way out. No DNS. Proxy variables are dropped from the environment.
- **No other programs** except this Python, `screencapture`, `pbcopy` /
  `pbpaste`, `ps` and, for an Android run, adb and scrcpy. `curl`, `open`,
  `osascript`, `sh` are refused.
- **No Apple Events** to other apps.
- The working directory is not on `sys.path` (`python -P`), so files there
  cannot stand in for the package.

`tests/test_offline.py` checks all of that through the real entry point, and
also that no module imports a network library and the code contains no URL.

### What the sandbox does not stop

Honest limits, so you can judge them:

- **Keystrokes and clicks on the Mac.** Posting input events is what the tool
  does, so a script written to misuse it could type into another Mac app.
- **Launch Services.** It has to stay reachable to find the iPhone Mirroring
  window; a script that deliberately calls `NSWorkspace.openURL` could still
  open a link in your browser. Nothing in this package does.
- **The phone.** `shell()` on Android runs on the phone, which has its own
  internet connection. The sandbox protects the Mac.
- **The adb server, on an Android run.** It runs outside the sandbox (started
  before it closes) because it reaches Wi-Fi phones over your network, and the
  run may talk to it. A script written to misuse that could make it connect to
  any host (`adb connect name.example:5555` looks the name up), which is a way
  off the Mac. An iPhone run is not allowed to reach adb at all.
- **Another sandbox.** Under an outer sandbox (for example an agent's own
  sandboxed shell) `phone-harness` refuses to run rather than run without this
  profile; run it from an unsandboxed shell.

Scripts are written by your agent. Read them when it matters.

## Install

macOS 15+ and [uv](https://docs.astral.sh/uv/) (`brew install uv`).

```bash
git clone https://github.com/Rus0d/phone-harness-offline ~/Projects/phone-harness-offline
~/Projects/phone-harness-offline/install.sh --skill
```

Dependencies are only the four Apple-framework bindings from pyobjc, installed
from `requirements.lock` with hashes. Details, updating and uninstalling:
[install.md](install.md). Phone setup: [iPhone](setup/ios.md),
[Android](setup/android.md).

## Following upstream

`UPSTREAM` holds the upstream release this fork is based on.
`scripts/upstream-sync.sh` lists newer upstream releases; `scripts/upstream-sync.sh TAG`
applies the changes to the files this fork keeps, three-way, without committing,
and prints every added line that looks like network, cloud, telemetry or update
code for review. The full procedure is in [CLAUDE.md](CLAUDE.md).

## Purchases in test accounts

Allowed when you ask for one, in sandbox / tester accounts only; the skill
tells the agent to read the purchase sheet and stop unless it says Sandbox or
test card. On iPhone a sheet that wants Face ID or a side-button double press
is yours to confirm. See the setup pages.

## Limits from upstream

OCR sees text, not icons. No multi-touch, camera or Face ID. Protected video
captures black. Unlocking the iPhone pauses iPhone Mirroring.

## Tests

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock
uv pip install --python .venv/bin/python --no-deps --no-build-isolation -e .
uv pip install --python .venv/bin/python pytest pip
.venv/bin/python -m pytest -q
```

## License

MIT, as upstream. See [LICENSE](LICENSE).
