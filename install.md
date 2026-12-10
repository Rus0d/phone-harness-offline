# Install

phone-harness-offline runs on macOS only: the no-network guarantee is a macOS
sandbox profile.

## 1. Tools

```bash
brew install uv                       # builds the venv
brew install android-platform-tools   # only for Android
```

## 2. The CLI and the skill

```bash
git clone https://github.com/Rus0d/phone-harness-offline ~/Projects/phone-harness-offline
cd ~/Projects/phone-harness-offline
./install.sh --skill
```

`install.sh` creates a venv in `~/.local/share/phone-harness-offline/venv`,
installs the four pyobjc packages and the build backend from
`requirements.lock` (every file checked against its hash), builds this
package from the checkout without touching an index, and links
`~/.local/bin/phone-harness`. `--skill` writes the agent's instructions to
`~/.claude/skills/phone-harness/SKILL.md` for Claude Code.

Without `--skill`, register it by hand for another agent:
`phone-harness skill > <skills dir>/phone-harness/SKILL.md`.

## 3. The phone

- iPhone: [setup/ios.md](setup/ios.md), then `phone-harness doctor ios`.
- Android: [setup/android.md](setup/android.md), then
  `phone-harness config set platform android` and `phone-harness doctor android`.

The last line of every doctor run is `running inside the no-network sandbox`.

## Updating

There is no update command and no update check. To take a new version, read
the diff, then:

```bash
git -C ~/Projects/phone-harness-offline pull --ff-only
~/Projects/phone-harness-offline/install.sh --skill
```

## Uninstall

```bash
rm -rf ~/.local/share/phone-harness-offline ~/.local/bin/phone-harness \
       ~/.claude/skills/phone-harness ~/.config/phone-harness-offline \
       ~/.local/state/phone-harness-offline ~/.phone-harness-offline
```

## Common problems

- **Screen Recording granted but capture is blank:** quit and reopen the app
  that runs the command (Terminal, the Claude app); macOS applies it on restart.
- **`Operation not permitted` from a script:** the sandbox refused a network
  call or a program. That is intended; see README.
- **Android `no-adb`:** `brew install android-platform-tools`, or set the path
  with `phone-harness config set android.adb /path/to/adb`.
