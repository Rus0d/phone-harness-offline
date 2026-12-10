# Android on the desk

Drives an Android phone over adb, from a Mac.

## Needs

- `./install.sh` from this repository, and adb:
  `brew install android-platform-tools`. Optional: `brew install scrcpy` for a
  live mirror window.
- Developer options on the phone: Settings > About phone > tap
  **Build number** 7 times.

## Steps only the user can do

- **USB:** Developer options > **USB debugging** on, plug in, tap **Allow**
  ("Always allow from this computer").
- **Wi-Fi** (Android 11+, same network as the computer): Developer options >
  **Wireless debugging** > **Pair device with pairing code**, then
  `phone-harness android pair CODE` with the 6 digits. The phone is remembered.

## Check

`phone-harness config set platform android` to make it the default, then
`phone-harness doctor android`. `locked` means unlock the phone; the harness
never types a PIN.

## How adb and the sandbox fit together

Before each run enters the sandbox, `phone-harness` starts the adb server
(`adb start-server`) outside it. The server is Google's program and talks to
the phone over USB or your Wi-Fi; the sandboxed run only reaches it on
127.0.0.1:5037. `shell(cmd)` runs on the phone, which has its own network: the
sandbox protects the Mac, not the phone.

## Test purchases

Add the phone's Google account as a licence tester in Google Play Console
(Settings > License testing). The purchase sheet then offers "Test card,
always approves" and nothing is charged. Keep real cards off that account, and
turn off "Require authentication for purchases" in the Play Store if the agent
should confirm the sheet itself.
