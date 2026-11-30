# Contributing

Run `python3 -m unittest discover -s tests -v` before submitting a change. Add a synthetic fixture that demonstrates a new supported layout and a nearby incompatible layout that must be left untouched.

Install the distribution's `acl` package to run the optional TPM-tool tests too; those tests are skipped when `getfacl` or `setfacl` is unavailable. They operate only on temporary files and mocked udev calls, without administrator access, the desktop app, or TPM hardware. Cover restoration and preservation of other ACL entries when changing that tool.

For local cross-distribution checks with Docker, run `bash scripts/test_distros.sh` or select one environment, for example `bash scripts/test_distros.sh debian`. The script tests Debian 13, Fedora 44, and Arch Linux sequentially, using a read-only repository mount and no host devices or credentials. Each container is limited to two CPUs and 1 GiB of memory. Logs and image digests are written to a newly created `/tmp/chatgpt-distro-tests.*` directory. Images are downloaded on first use; containers are removed afterwards. These checks do not replace desktop, hardware, or reboot testing.

For compatibility reports, include the desktop app version, distribution, installation path, repository commit (`git rev-parse --short HEAD`), whether the entry appears after a full restart, and redacted output from `python3 run.py --check`. Debian package users may also include the helper version from `dpkg-query -W chatgpt-show-other-devices`.

Report UI visibility and actual device pairing separately. A visible tab alone is not proof of successful remote control.

Record new validated environments in [validation scope](docs/implementation.md#validation-scope), including app/package version, OS release or rolling status, architecture, Python version, and the exact features tested. Distinguish manual runtime validation from synthetic tests and configured CI targets.

Do not attach `auth.json`, tokens, cookies, device keys, chat history, application archives, proprietary JavaScript bundles, or project files. A minimal synthetic reproduction is preferred. Do not remove matching or integrity checks to accommodate an unknown application layout.

Use the issue tracker for ordinary compatibility failures. See [SECURITY.md](SECURITY.md) for security reports.
