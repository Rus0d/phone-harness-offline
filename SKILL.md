---
name: phone-harness
description: "Use this when the task needs the user's own phone. Controls an iPhone through the Mac's iPhone Mirroring window or an Android over adb, from a macOS sandbox with no network: open apps, tap, type, swipe, read the screen."
---

# phone-harness

The main helpers are listed in [Helpers](#helpers).

Direct control of the user's own phone from Python scripts (phone-harness-offline:
no cloud, no telemetry, no network). The same helpers drive every
kind of phone below; what differs is how each one sees and touches the screen,
and that is what the per-phone sections below are for. Read **Which phone**, the
shared **Working method**, and then only the section for the phone in front
of you.

## Setup

Run `phone-harness doctor` (or `doctor android`), tell the user in a sentence
or two which phone you can drive, and use it.

| Mode | Needs |
| --- | --- |
| Personal iPhone | macOS 15+, iPhone Mirroring paired to an iOS 18+ iPhone, Accessibility + Screen Recording for the app that runs Python |
| Android on the desk | macOS; adb; USB debugging (or Wireless debugging, Android 11+) |

- If something is missing, name it and the one step the user can take.
- Detail: `setup/ios.md` and `setup/android.md` in the phone-harness-offline repository.

## The sandbox

Every `phone-harness` run is re-executed inside a macOS sandbox: no network
(an Android run may reach only the adb server on localhost:5037 and scrcpy),
no DNS, no Apple Events, and no programs other than this Python,
`screencapture`, `pbcopy`/`pbpaste`, `ps` and, on Android, adb and scrcpy.
Android needs the platform said up front (`PHONE_HARNESS_PLATFORM=android`,
`config set platform android`, or an `android` command): an iPhone run cannot
reach adb. If it says it is "already inside another sandbox", the shell you
called it from is sandboxed: run it unsandboxed, do not look for a way around. A script that tries `urllib`, `curl` or `open` fails with
"Operation not permitted" - that is the guarantee working, not a bug to route
around. Never try to work around it (no `NSWorkspace.openURL`, no typing URLs
into Mac apps): if a task needs the network on the Mac, it is not a task for
this tool.

## Helpers

- `ensure_device()` - Screen bounds once the device is usable, or raises with what the user has to do.
- `screen(min_confidence=0.3)` - Visible text as `{text, confidence, source, x, y, w, h}` boxes. On Android the boxes come from the accessibility tree; on iPhone Mirroring they come from recognizing text.
- `screenshot(path=None)` - Capture the screen to a PNG, print its path, and return it.
- `find_text(query, exact=False)` - Visible text boxes matching `query`.
- `tap_text(query, index=0, exact=False)` - Tap the center of visible text matching `query`.
- `tap(x, y)` - Tap one point.
- `long_press(x, y, duration=0.8)` - Press and hold a point.
- `type_text(text, delay=0.03, keystrokes=False)` - Type into the focused field.
- `press(combo)` - Press a key, such as `press("enter")`.
- `open_app(name)` - Launch an app and return the app id that launched.
- `swipe(direction, distance=0.4, at=None)` - Flick. `direction` is finger motion: `"up"`, `"down"`, `"left"`, or `"right"`.
- `scroll(direction="down", amount=0.3, at=None)` - Scroll. `direction` is the content to reveal: `"down"`, `"up"`, `"left"`, or `"right"`.
- `scroll_screen(direction="down", amount=0.6, settle=2.5, moved_thresh=None, at=None)` - One scroll, then the text on screen before and after.
- `scroll_until(done, direction="down", amount=0.6, max_scrolls=60, settle=2.5, at=None)` - Scroll until `done(boxes)` is truthy or the screen stops changing.
- `scroll_collect(extract=None, key=None, direction="down", amount=0.6, max_scrolls=400, end_after=3, settle=2.5, on_progress=None, at=None)` - Scroll a list and return `{items, stop, scrolls}`.
- `home()` - Go to the Home Screen.
- `back()` - System Back, where the phone has one.
- `app_switcher()` - Open the app switcher.
- `wait_stable(timeout=6.0, interval=0.5, settle=2)` - Wait until the screen stops changing.
- `wait_for_text(query, timeout=10.0, exact=False, interval=0.5)` - Poll until `query` is visible; return its box, or None.
- `wait_for_app(app_id, timeout=10.0, interval=0.3)` - Poll until `app_id` is the foreground app.
- `ui()` - The accessibility tree, where the device has one.
- `tap_ui(query, index=0, exact=False, clickable_only=False)` - Tap an element in the accessibility tree.
- `current_app()` - Foreground app id, where the device exposes one.
- `list_apps(include_system=False)` - Installed app ids.
- `screen_info()` - `{window, frontmost, img_px}`: bounds, focus, and capture size.
- `find_window()` - Screen bounds `{x, y, w, h, id}`, or None if there is no device.
- `image_point(x, y, image_size=None)` - Convert a screenshot pixel to a screen point.
- `tap_image_point(x, y, image_size=None)` - Tap a point taken from a screenshot.
- `connection_state()` - Backend state string; `"ready"` means usable.
- `shell(cmd, binary=False, timeout=60)` - Run a shell command on the phone, where the device has a shell.

## Which phone?

| Phone | How it is reached | Eyes | Hands | Read |
| --- | --- | --- | --- | --- |
| **Android on the desk** - USB or paired Wi-Fi | the harness finds it | accessibility tree (exact), Vision OCR fallback on a Mac | adb `input` | Working method, then **Android** |
| **Personal iPhone** - the user's own phone, through the Mac's iPhone Mirroring window | the harness opens Mirroring and presses Connect; the user locks the phone | screenshots + Vision OCR | HID-level CGEvents into the window | Working method, then **iPhone** |

`phone-harness config` shows the default platform (`ios`) and every other
setting. `PHONE_HARNESS_PLATFORM=android` overrides per call.

**When not to use any of them:** if the task is doable on the Mac or the web -
a website, an API, an app with a web equivalent - do it there and leave the
phone alone. Use a phone when the task genuinely needs one: phone-only apps,
things tied to a phone number or 2FA, checking how something looks on a phone.

## Working method (every phone)

```bash
phone-harness <<'PY'
# task: report the OS version and model name from Settings
# step: open Settings, find About, read the screen
open_app("Settings")
print([o["text"] for o in screen()][:10])
PY
```

- Invoke as `phone-harness` with a heredoc. Helpers are pre-imported. Start
  every script with `# task:` (the user's request in one sentence, identical
  across the scripts of one request) and `# step:` (what this script does).
- **Tell the user what you are doing as you go.** A phone task is many short
  scripts and the user sees none of them: one line before each script (what
  you are about to do), one line after (what you saw). Never run two scripts
  in a row in silence. The `# task:`/`# step:` comments are not this - the user
  cannot see them.
- **Read with `screen()`, not by eyeballing screenshots.** Every visible string
  comes back with a tap-ready centre: `[{text, confidence, source, x, y, w, h}]`.
  Filter in Python before printing. `tap_text("Weather")` taps by label and,
  on failure, raises with what IS visible - read the exception before retrying.
  `screenshot()` costs more but shows what OCR cannot: icons, images, state.
- **Act, verify, adapt.** There is no DOM to assert against and no return value
  that means "it worked", so:
  1. Name what should change before you act - a title, a row, a field's
     contents. Most phone failures are silent no-ops; if you cannot name the
     expected change you cannot tell success from one.
  2. Do one thing, then check that one thing: `wait_for_text("Got it")`,
     `wait_for_app("com.android.chrome")` or `wait_stable()`, then one `screen()`.
     Do not `wait(n)` for a screen to load.
  3. Once a sequence is proven, batch it: a whole sub-task in one script is far
     faster than a call per turn. Keep one cheap check at the end.
  4. When a check fails, isolate: re-run that one action, look at the screen,
     form one guess, test it. Do not re-run the batch hoping it lands.
  5. Keep what you learn in the agent workspace's `agent_helpers.py`.
     An install uses `~/.phone-harness-offline/agent-workspace`, so a
     reinstall does not wipe it. A checkout of this repo uses its own `agent-workspace/`.
     `PH_AGENT_WORKSPACE` overrides that path. The directory is
     created from the defaults only when it is missing. An existing
     workspace is never overwritten. To get a fresh default, delete the
     workspace folder; it is recreated on the next run.
- **The harness reports, you decide.** Helpers return observations, never a
  verdict on your intent. Diff two `screen()` sets, watch one label, count rows,
  poll until something appears - whatever matches what you asked for.
- **Navigation:** `home()`, `back()`, `app_switcher()`, `open_app("Notes")`,
  `type_text("...")`, `press("enter")`, `long_press(x, y)`, `tap(x, y)`.
- **`scroll` says what you want to SEE; `swipe` says which way the finger
  goes.** English disagrees the same way - "scroll down the page" and "swipe
  up for the next video" describe the same motion. `scroll("down")` reveals
  what is further down; `swipe("up")` is a thumb flick, the phrasing everyone
  uses for "next". `scroll`, `scroll_screen`, `scroll_until` and
  `scroll_collect` take the content direction; only `swipe` takes finger
  motion. `"left"`/`"right"` work on both. Which one moves what differs per
  phone - see each section.
- **Walking a list:** `scroll_until(done)` stops when your predicate on the
  visible boxes is met; `scroll_collect(extract, key=...)` walks and de-dupes,
  returning `{items, stop, scrolls}` with `stop` of `'reached-end'` or
  `'max-scrolls'`. Both end on YOUR check, so an extractor that misses rows
  ends the walk early. `scroll_screen()` is the single step and returns
  `{before, after, boxes}` for you to judge. `at=` aims the gesture at an
  inner list or strip; only the scroll view under that point moves.
- **`type_text` needs a focused field** on every phone. Tap the field, wait for
  the keyboard, then type; verify with `screen()`, because unfocused text goes
  elsewhere or nowhere.
- **Consent.** This is the user's real phone and real accounts. Stop and ask
  before anything outward-facing or hard to reverse: sending, posting,
  following, purchasing, deleting, changing settings. Never type a PIN, a
  password or a 2FA code: ask the user to do it on the phone.
- **Purchases only in test accounts, and only when the task asks for one.**
  On iPhone that is a Sandbox Apple Account (Settings > Developer > Sandbox
  Apple Account) or a TestFlight build; on Android, a Google Play licence
  tester with a test card. Before confirming a purchase sheet, read it with
  `screen()` and check it says Sandbox / test card; if it does not, stop and
  ask. A sheet that wants Face ID or a double press of the side button is the
  user's to confirm - ask them, then continue.
- **The harness reconnects what it can; the rest is the user's.** On a
  personal iPhone, start the task with `ensure_device()`: it opens iPhone
  Mirroring if it is closed, presses the window's Connect once, and brings
  the window to the front so the user can watch. Pairing, unlocking, tapping Allow,
  locking an iPhone that says "iPhone in Use" or "Timed Out": when the
  harness still says the phone is not
  reachable, relay its message and ask - never loop-poll. Retry once after
  the user says it is done; that retry presses Connect again.

## Android

The phone is reached over adb - a USB phone if plugged in, else the paired
Wi-Fi phone - so there is nothing to select.
`phone-harness android` shows known phones and what is attached.

```bash
PHONE_HARNESS_PLATFORM=android phone-harness <<'PY'
open_app("chrome"); wait_for_app("com.android.chrome")
tap_ui("Got it")                    # exact label from the accessibility tree
PY
```

- **Coordinates are device pixels;** the screenshot is 1:1 with `tap(x, y)`.
- **`screen()` is the accessibility tree** (`source: "tree"`) - exact, no
  misreads. Prefer `ui()` / `find_nodes()` / `tap_ui()`: they also see
  elements with no visible text (icons with a content-description, fields by
  resource-id like `tap_ui("url_bar")`).
- **Some screens never give up their tree** - a playing video, some Settings
  pages. On a Mac, `screen()` then reads the screenshot with Vision instead
  (`source: "pixels"`, fuzzier, still tap-ready; the first read costs ~12s
  while uiautomator gives up, later reads are fast). Elsewhere it raises
  saying so; take a `screenshot()` and look at it instead of retrying.
  `ui()` / `tap_ui()` need the real tree and keep raising on such screens.
- **adb is the native language here, and it is first-class.** `shell(cmd)`
  runs `adb shell cmd` on whichever phone the harness chose: `shell("input tap
  360 640")`, `shell("input keyevent KEYCODE_BACK")`, `shell("am start -n
  pkg/.Activity")`, `shell("dumpsys notification --noredact")`, `shell("pm list
  packages -3")`. The input helpers are one-line wrappers over the same
  commands - use whichever you think in. What the harness adds: finding and
  reconnecting the phone, and the screen as a short list instead of XML.
- **`scroll` and `swipe` are different gestures here.** `scroll` moves the
  content and stops: no momentum, the same distance every time, so use it (and
  `scroll_until` / `scroll_collect`) to walk a list without skipping rows.
  `swipe` is a flick and coasts past whatever was next - right for "next
  video" or changing pages, wrong for reading a list.
- `open_app("TikTok")` takes the name a person would say, a package id, or a
  fragment of one, and returns the package it launched; when nothing matches,
  the error lists what is installed. `back()`, `current_app()`, `list_apps()`
  exist.
- `press()` takes single keys only (`"enter"`, `"back"`, `"tab"`); chords
  raise Unsupported. `type_text` types ASCII: adb cannot type emoji or
  accented letters.
- **Verify cheaply, then read.** adb reports nothing about outcomes - a tap on
  empty space "succeeds". After an action: `wait_for_app(...)` (~0.1s a poll)
  or `wait_for_text(...)` (returns the box or None), then `ui()`/`screen()` once.
  The tree costs ~2-3s a call on a slow phone and a screenshot ~0.5s, so
  batching a proven sub-task is worth a lot; a batch of unverified steps fails
  silently and tells you nothing about which one broke.
- No focus to keep: nothing on the Mac has to be frontmost, and
  `interruption(before, after)` always reports nothing disturbed.
- **A desk phone locks itself** after its screen timeout. `connection_state()`
  reports `locked`; taps and `screen()` refuse with the same message. Ask the user
  to unlock - never type a PIN. `screenshot()` still works locked, so you can
  show them what you see. For a task longer than a minute, ask the user, then
  `phone-harness android awake --bg` keeps it awake without changing any phone
  setting; `phone-harness android rest` ends that.
- Connecting a desk phone is the user's job (USB debugging + Allow, or
  Wireless debugging + `phone-harness android pair CODE`); on `no-device` the
  error names the missing step - relay it, don't retry-loop.
- **A saved primary that is unreachable is a failure, not a different phone.**
  If `phone-harness android use` has named a primary and that phone cannot
  be reached, the error says the primary is unreachable. Do not expect the
  harness to connect some other paired or mDNS phone instead. When no
  primary is configured, a USB phone that is plugged in is still used.

## iPhone (iPhone Mirroring)

The Mac's iPhone Mirroring app renders the phone as a window; the harness
captures that window and OCRs it with Vision for eyes, and posts HID-level
events into it for hands. All coordinates are global macOS screen points.

- **Start every task with `ensure_device()`.** It is the first call on every
  phone, including iPhone Mirroring. It opens iPhone Mirroring
  if it is not running, brings the window to the front so the user sees what
  you see, presses the interstitial's Connect once through accessibility,
  and waits for the live stream. A phone that is in use shows up within
  about three seconds and it raises then, with the window's own words,
  rather than sitting out a timeout. It is the cheapest first line a script
  can have: a phone that cannot be driven fails there, not five taps in.
  Call it once in the first script of a task, not before every action.
  After that, the default build works the phone **without taking the user's focus**: capture
  is by window id and taps and keystrokes are event records delivered straight
  to the app. Scrolling is the exception - macOS routes a scroll to whichever
  window sits under the pointer, so a scroll raises the mirroring window for
  the length of the gesture and hands focus straight back. Expect a brief
  flicker on scrolls and nothing on anything else. `PHONE_HARNESS_BACKGROUND=0`
  forces the classic path, which focuses before every action.
- **Icons without labels:** `screenshot()`, view the image, and use
  `tap_image_point(x, y, image_size=...)` with coordinates measured in the
  screenshot. Do **not** pass screenshot pixel coordinates to `tap()`: it
  expects global screen points. If using `tap()`, convert with `image_point()`
  from the current `screen_info()`; never estimate the window offset.
- **Use `scroll` for anything scrollable.** On macOS 26 a vertical touch-drag
  is dropped, so `swipe("up")`/`swipe("down")` move nothing in a list or a
  feed - measured on Settings and on TikTok. Horizontal still works, so
  `swipe("left")` / `swipe("right")` remain the way to flip Home Screen pages
  and carousels, which a scroll cannot do. (Breaking change: `scroll` used to
  take finger motion too, so the old `scroll("up")` is today's
  `scroll("down")`. `swipe` is unchanged.)
- `open_app("Notes")` goes through Spotlight.
- **Home-Screen labels are not tap targets.** `tap_text("Weather")` hits the
  label and nothing happens; the icon is ~35 points above it. Use
  `tap_icon("Weather")` (agent helper) on the Home Screen; `tap_text` works
  for in-app buttons and list rows.
- **`type_text` pastes; it does not type.** The keystroke path runs through
  iOS autocorrect, which rewrites words as they land ("Thu" becomes "thru").
  Pass `keystrokes=True` for fields that need real key events. The typed text
  stays on the Mac clipboard afterwards. If a tap will not take focus,
  `press("tab")` moves between fields.
- **What the harness cannot clear is physical.** Connect only works while
  the iPhone is locked; "iPhone in Use" and "Timed Out ... due to iPhone use"
  mean it was not. `ensure_device()` presses Connect once and then raises
  quoting the screen (`connection_state()` is `ready` / `blocked` /
  `no-window` / `not-running`). `connection_detail()` returns the labels and
  button titles in the window, with no screenshot, so you can see why it is
  blocked. **STOP and relay the error.** It names the next step: lock the
  iPhone when the window says in use, timed out, or lock your iPhone; approve
  or cancel when the Mac asks for Touch ID or a password (never type one);
  otherwise clear the window on the Mac. Retry once when the user says it is
  done. When the phone was in use, the app reconnects by itself the moment
  the phone is locked, so that retry usually finds it live; if not, it
  presses Connect again. Do not press it yourself in a loop and do
  not tap the window (an interstitial is a Mac view; taps meant for the
  phone go nowhere). **Unlocking the physical phone pauses the session**
  ("iPhone in Use") - the same rule applies mid-task. Taps, scrolls, swipes,
  typing, key presses, `open_app`, and `home` raise that same
  message and do not press Connect. `screenshot()` and `screen_info()` still
  work while the mirroring window is open, including when the state is
  blocked. Call `screenshot()` to see what the window shows. Ask the user
  to do what the error says, then call `ensure_device()` and continue from
  the step that raised.
  The Mac login prompt that
  sometimes appears in the window is never typed into.
- **Unfocused input is swallowed silently - for events you post yourself.**
  The helpers are immune in the background build, but raw CGEvents and the
  `PHONE_HARNESS_BACKGROUND=0` path need the window frontmost: `activate()`
  before posting, and re-activate if a click steals focus. The failure looks
  exactly like "scrolling is broken" or "the list already ended" - when a
  gesture changes nothing on screen, check focus before inventing another
  theory.
- **The window is a video stream.** macOS accessibility sees nothing inside
  it; AppleScript `click at` fails silently. Only HID-level CGEvents work.
- **The window moves.** Never cache coordinates across calls; `screen()` and
  `swipe()` re-query bounds every time.
- Mouse taps map to touches 1:1, but there is no multi-touch: no pinch, no
  two-finger gestures.
- Raw Quartz is the escape hatch: `import Quartz` in your script for anything
  the helpers don't cover - but raw CGEvents don't ride the helpers' delivery
  path, and where they land is its own question per event type. Check what
  actually happened on screen rather than assuming the event arrived.

For task-specific edits, use the agent workspace's `agent_helpers.py`:
`~/.phone-harness-offline/agent-workspace` for an install. A checkout of this repo uses its own
`agent-workspace/`. `PH_AGENT_WORKSPACE` overrides that. Installs seed
that directory from the packaged defaults when it does not exist yet;
an existing workspace is left as it is. To get a fresh default, delete
the workspace folder; it is recreated on the next run. For setup or
permission problems, read `install.md` in the phone-harness-offline repository.

## Version

`phone-harness --version` prints `phone-harness-offline <version>`. There is
no update command and no update check: a new version is installed by hand
from the repository, after reading the diff.
