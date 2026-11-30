# Authorization troubleshooting

Showing the device-control tab and authorizing a controller are separate steps. The UI patch does not grant hardware access or bypass account checks.

## Cannot open Linux TPM device

The app may need read/write access to `/dev/tpmrm0`, the TPM resource-manager device. Check access as the normal desktop user:

```sh
python3 scripts/tpm_user_access.py --user "$(id -un)" --check
getfacl -p /dev/tpmrm0
```

If the device is missing or the error is not a permission failure, do not grant permissions blindly. Investigate hardware availability and system policy first.

For confirmed permission failures, `python3 run.py` offers a separate reversible rule. It requires the ACL tools and `udevadm` 254 or newer. An administrator may also run the helper directly:

```sh
sudo python3 -I scripts/tpm_user_access.py --user "$(id -un)" --apply
```

The helper preserves the shared ACL mask, saves the selected user's original ACL entry, installs a narrowly matched udev rule, triggers the device, and verifies that the user can open it. It refuses unrelated rules and policies whose mask does not allow read/write access.

This grants access to the user's processes, not just ChatGPT. It does not send TPM protocol commands or access the raw `/dev/tpm0`. Authentication and enrollment remain mandatory. Existing usable access is not changed by the launcher.

Undo the persistent rule and restore the recorded user entry:

```sh
sudo python3 -I scripts/tpm_user_access.py --user "$(id -un)" --restore
```

State is stored in `/var/lib/chatgpt-tpm-user-access/`; the rule is `/etc/udev/rules.d/72-chatgpt-tpm-user-access.rules`. UI archive restoration does not undo this separate policy. If a temporary ACL was applied beforehand, the helper records that entry as the baseline; restoration will retain it.

To verify persistence, reboot and run `--check` as the normal user before applying any permission fix again. Then test an actual connection.

## Passkey verification

A browser prompt to scan a QR code with a device holding an `openai.com` passkey is identity verification. It does not choose the controlling device. Complete normal verification using the registered passkey or security key, then return to the desktop app and follow its pairing flow.

## State mismatch or expired enrollment challenge

Old authorization pages or callbacks may no longer match the current request. Close old pages, fully exit the desktop app, reopen it, and start one fresh authorization request. Complete verification promptly using only the newly opened page. Challenge lifetime is controlled by the server and is not changed by this project.

If the problem persists, report the exact error and app version. Never share full callback URLs, authorization codes, tokens, cookies, device keys, account files, or application archives.
