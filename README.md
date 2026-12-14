# ChatGPT Linux: Show Other Devices

English · [简体中文](README.zh-CN.md) · [فارسی](README.fa.md) · [Русский](README.ru.md) · [Español](README.es.md)

A reversible patch that reveals **Settings → Connections → Control other devices** in compatible ChatGPT desktop installations on Linux. Clone and run; no companion package or additional Python dependencies required.

> **Update — 2026-12-14:** On our **Manjaro Linux (rolling, x86_64)** system, **ChatGPT 26.1212.21740** shows **Control other devices** without this UI patch. Both application archives match the installed package's SHA-256 checksums. **Skip the patch if the tab is already visible.** This observation covers this version and setup; authorization and TPM access remain separate.

> **Status: limited maintenance.** No new features are planned. The repository remains available for older affected builds and recovery; maintenance is limited to critical fixes and documentation.

![Illustrated comparison: the hidden device-control tab before and after the patch](docs/assets/before-after.png)

## How it works

The launcher discovers the app and checks its identity, JavaScript layout, permissions, and SHA-256 integrity. It changes only known UI visibility checks in `app.asar`, preserving archive sizes and offsets. A verified original backup is saved before atomic replacement. Unsupported installations are left untouched.

Login, MFA, pairing, and server-side permissions are unchanged.

## Tested compatibility

Verified on **Manjaro Linux (rolling, x86_64)** with ChatGPT **26.1120.50957** (package `26.1120.50957-1`): automatic discovery, patching, restoration, authorization, and a remote connection. The original project tested **26.1027.30824** on a Debian/Ubuntu-family system; its exact OS release was not recorded. See [validation details](docs/implementation.md#validation-scope). Other installations are checked structurally, not assumed compatible.

The 48-test suite also passed in Debian 13, Fedora 44, and Arch Linux containers. Container tests cover the helpers and synthetic archives, not the desktop app, real TPM hardware, or reboot persistence.

Observation dated **2026-11-30**: the tab was hidden in the unmodified Linux build tested here (`26.1120.50957`). Existing client code and a successful patched connection do not establish official Linux support or explain the rollout decision.

## Run

Requires Linux, Python **3.10+**, a compatible writable installation, and administrator access for changes. Run as your normal user; the launcher requests `sudo` when needed.

```sh
git clone https://github.com/themaqs/chatgpt-linux-show-devices.git
cd chatgpt-linux-show-devices
python3 run.py --check
python3 run.py
```

Quit ChatGPT completely before applying or restoring a patch. Reopen it afterwards and follow the normal authorization flow.

For a custom location or multiple installations:

```sh
python3 run.py --source /absolute/path/to/resources/app.asar
```

After every ChatGPT update, check whether the tab is now available natively. If it is, stop using this workaround. Otherwise, quit the app and rerun `python3 run.py --check`, then `python3 run.py`: updates can replace the patched archive. This workflow installs no automatic update hooks. Never force an unsupported layout.

Read-only images and unknown archive layouts are not supported. Compatibility depends on the installation, not just the distribution.

## Backup and recovery

Backups and state are saved under `/var/lib/chatgpt-show-other-devices/`, with separate directories for custom paths. The current original and one previous original are retained.

With ChatGPT closed, run from this repository:

```sh
python3 run.py --restore
```

If the app cannot open, restore directly from a terminal without starting it:

```sh
sudo python3 -I src/repair.py --restore
```

Use the same `--source` for custom installations. Only a matching patched archive and verified backup are restored; a newer, unrelated app is not overwritten. Keep the repository and backups until testing is complete.

## Optional TPM access

If authorization fails because the user cannot open `/dev/tpmrm0`, the launcher can offer a reversible per-user `udev` rule. Requires `acl` tools and `udevadm` **254+**. This grants access to that user's processes, not just ChatGPT, and needs separate consent. `--yes` approves only the UI patch.

Undo TPM permissions separately:

```sh
sudo python3 -I scripts/tpm_user_access.py --user "$(id -un)" --restore
```

## Further information

[Troubleshooting](docs/authorization-troubleshooting.md) · [Implementation](docs/implementation.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

The original Debian packaging remains in `packaging/debian/`.

## License

[MIT](LICENSE). Unofficial; not affiliated with or endorsed by OpenAI. No upstream application files or account data are distributed.

Thanks to [DiYulin](https://github.com/DiYulin/chatgpt-linux-show-devices) for the original implementation and reversible patch design.
