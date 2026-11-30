# Security

This tool writes an application archive with administrator privileges. The clone-and-run launcher requests elevation only for changes; the original Debian package can also invoke the helper from a file trigger. Root ownership is required by default. Review the source before granting administrator access. It is an unofficial local modification and can stop matching after upstream changes.

The optional `--trusted-owner UID` explicitly trusts one non-root installation owner without depending on a distribution or account name. The owner can change the app, so this must be a deliberate administrator decision, not automatic UID discovery or a publisher-authenticity check. Parent directories must also have reviewed ownership and safe permissions. State and independent backups remain root-owned, while restoration preserves the original app UID/GID. Debian hooks retain the original root-only default. See [installation ownership](docs/implementation.md#installation-ownership) for invocation and removal requirements.

The intended boundary is the reviewed UI visibility checks. Authentication, MFA, pairing, remote-host authorization, Electron executable fuses, and server decisions are outside this project's scope.

The optional `scripts/tpm_user_access.py` is independent of the UI patch and is not installed by the Debian package. The launcher offers it only with separate consent. An administrator can explicitly grant one local user access to `/dev/tpmrm0` and persist it with a udev rule. This grants access to processes running as that user, not just the desktop app. The tool preserves the shared ACL mask, refuses unrelated rules, saves the selected user's original entry, and provides restoration. It never sends TPM commands or bypasses identity or enrollment checks. See [authorization troubleshooting](docs/authorization-troubleshooting.md) before choosing to use it.

Please use GitHub private vulnerability reporting when available for vulnerabilities in this helper. Do not publish credentials, account data, device keys, proprietary application archives, or exploit details that expose other users. Ordinary compatibility reports can be public.

The helper validates its target layout and asset integrity, uses root-owned state, keeps verified original backups, and declines unknown layouts. These checks reduce accidental changes; they are not a general verification of every upstream application file.
