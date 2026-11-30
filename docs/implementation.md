# Implementation and compatibility

The default target is `/usr/lib/chatgpt/resources/app.asar`. Only the official app identity `openai-codex-electron` is accepted. The original single-asset layout and the reviewed two-chunk Rspack layout are supported structurally; installation ownership and permissions must still pass the existing checks.

For the original single-asset layout, the helper requires all of the following before preparing a change:

1. One assignment reads the known gate `782640499`.
2. One variable directly inverts that value.
3. That inverted variable is passed as `showControlOtherDevices`.
4. The expected device-control UI text is present.
5. The target asset has the expected, valid single-block SHA-256 metadata.
6. Replacing the expression and its two hash references leaves all unrelated archive metadata unchanged.

The gate-read expression is replaced by a padded constant false expression. Its inverse then allows the local entry to show. A fresh file is prepared beside the archive, checked, backed up, and installed with an atomic rename. Sizes and offsets are preserved. No debugger, inspector endpoint, account token, or network API is needed by the distributed helper.

For the Rspack layout observed in app `26.1120.50957`, exactly two numeric, hashed JavaScript assets under `webview/assets/async/` must contain the gate. Both must define the same module identity and export the gate constant as `K0`, alongside the navigation output `V4`. Each navigation predicate must negate the gate read before adding `access-other-devices`. One chunk must also import `K0`, invert its gate read, and pass the result as `showControlOtherDevices`; the other must consume `V4` for connections navigation. Unknown, missing, or ambiguous relationships are rejected. Three gate reads are replaced with padded `!1` expressions while preserving the navigation readiness conditions. Both assets and their single-block SHA-256 metadata are prepared and checked before one archive replacement. Rspack state uses an `assets` list; existing single-asset state keeps its `asset` field. Whole-archive backup and restoration are unchanged.

The Debian `interest-noawait` trigger watches the archive path. Trigger failures are recorded without failing the main app's package update. `--status` reports whether the current archive hash matches the last successfully patched hash, along with the most recent result.

`state.json` records the original hash, patched hash, version, asset, and backup path. Recovery information is saved before replacement, so interruption before the rename leaves the original intact and a later run can retry. Only the helper's own backup directory is pruned; it retains the current original plus one previous original. Removal restores only an exact matching patched archive.

The helper can adopt the original locally tested `26.1027.30824` patch when its exact full hash and verified original backup match. Those hashes identify application bytes, not account or device data. The repository distributes neither archive.

## Installation ownership

The default root-owned installation policy and Debian lifecycle commands are unchanged. Non-root ownership is never accepted based on a distribution, account name, or a hard-coded UID. An administrator who has reviewed a non-root-owned installation can explicitly select `--trusted-owner UID` with either `--ensure` or `--restore`. This trusts that owner's ability to change application files; it is not evidence that the package came from a trusted publisher. Inspect numeric ownership with `stat -c '%u:%g %a %n' /usr/lib/chatgpt/resources/app.asar` before making this decision. Use the reviewed numeric UID, rather than blindly copying a name such as `nobody` or automatically trusting whatever UID the next update supplies.

The opt-in requires a regular archive without group/other write permissions. Every ancestor must be a real directory owned by root or the explicitly trusted UID, without group/other write permissions. Root-owned state remains mandatory. A non-root-owned original is backed up with an independent, root-owned copy instead of a hard link. New state records its original UID and GID, and restoration reapplies those values. Existing root-owned backups and state remain compatible.

Trust is per invocation and is not silently persisted. From the repository directory, after explicitly reviewing owner UID `12345`, use `sudo python3 -I src/repair.py --ensure --trusted-owner 12345` and `sudo python3 -I src/repair.py --restore --trusted-owner 12345`. Existing Debian hooks do not pass an owner override; they continue to handle root-owned installations only. Restore an opt-in installation manually before removing/purging the helper. Package-manager integration for opt-in installations and read-only/sandboxed packaging formats are separate work; this ownership option does not make every Linux installation automatically writable or supported.

## Alternate installation paths

Use `--source /absolute/path/to/resources/app.asar` with `--ensure`, `--restore`, or `--status` to select another installation. The helper does not search for installations or choose among multiple matches. Relative paths and `..` components are rejected. For custom paths, all ancestor directories must pass the ownership and permission checks even if the archive itself is root-owned. Symlinked archives and ancestor directories are not accepted for modification. All existing application-identity, layout, and integrity checks remain required.

The default path continues to use `/var/lib/chatgpt-show-other-devices/` directly. Each custom path uses `/var/lib/chatgpt-show-other-devices/installations/<SHA256-of-path>/`, with its own lock, results, state, and backups. New state records the selected source path and refuses reuse for a different archive. Old state without this field is accepted only for the original default installation. `--status` includes `source` and `state_dir` for diagnostics and does not create directories. The optional legacy backup is looked up beside the selected archive, never beside another installation.

From the repository directory, use `python3 run.py --source /opt/chatgpt/resources/app.asar`, inspect with `python3 run.py --check --source /opt/chatgpt/resources/app.asar`, and restore with `python3 run.py --restore --source /opt/chatgpt/resources/app.asar`. Add the explicitly reviewed `--trusted-owner UID` on modifying commands if necessary. Always supply the same path on later operations; moving an installation does not migrate recovery state automatically.

Debian's existing trigger and maintainer scripts still target only the default path. They neither discover nor automatically restore custom installations. Restore each custom installation manually before removing the helper, especially before Debian purge deletes its whole state directory. Automatic update hooks for other installation paths and package managers are not implemented in this step. Selecting a path also does not make read-only packages such as mounted AppImages or sandboxed installations writable.

## Clone-and-run launcher

The repository-root `run.py` discovers archives from running executable paths,
PATH launcher locations, and bounded conventional system/user directories. It
never executes a discovered launcher or scans account credentials. Multiple
candidates require an explicit `--source`; it does not guess which one to patch.
`--check` performs read-only inspection, including integrity validation through
the same `patch_plan()` used by `ensure()`, without creating recovery state.
The privileged helper revalidates everything under its own lock before writing.

The launcher refuses UI changes while the selected application executable is
still running. An already-enabled installation can be checked without closing
the app. A UI change requires confirmation or `--yes`; persistent TPM access
has separate consent and is never implicitly approved by `--yes`. TPM checks
only open and close the resource-manager device. No TPM commands are sent.
After an attempted UI patch, the launcher verifies the recorded patched hash
before offering any TPM change. Restoring the UI does not remove TPM policy.
The existing Debian entry point and lifecycle scripts remain independent.

## Validation scope

### Upstream availability

As checked on 2026-11-30, upstream issue [openai/codex#52641](https://github.com/openai/codex/issues/52641) already tracks the missing Linux controller tab. A project contributor stated on 2026-10-12 that controlling other devices was not yet supported on Linux and was planned for the future. This workaround's successful local test does not establish official support. Check the unmodified app after updates and stop applying the workaround when native support becomes available.

| App version | Operating system | Verified behavior |
| --- | --- | --- |
| `26.1120.50957` | Manjaro Linux, rolling, x86_64; package `chatgpt-desktop 26.1120.50957-1`; Python `3.14.10` | Discovery, read-only inspection, patching, exact restoration, UI visibility, authorization, and an actual remote connection. |
| `26.1027.30824` | Debian/Ubuntu-family Linux; exact distribution release not recorded by the original project | Original UI patch, Debian file trigger, and already-enabled detection. Full remote pairing was not asserted. |

The Manjaro validation was performed on 2026-11-30. Its optional TPM rule passed udev validation and device-event access verification; persistence across a full reboot remains to be confirmed. The Debian/Ubuntu result is retained from the original project's documentation, not a new test of this fork. These results do not imply compatibility with every Linux installation or future release.

Unit tests use generated archives to test update reapplication, minified variable and asset-name changes, repeatability, exact restoration, backup retention, invalid integrity metadata, duplicate matches, changed UI relationships, and symbolic links. CI additionally exercises installing, triggering, and purging the companion package without an upstream app installed.

Rspack tests use independently written synthetic modules, including incomplete relationships and corrupt second-chunk integrity. When Node.js is available, an additional test evaluates those synthetic modules with mocked dependencies to check visibility for both gate values and preserve readiness checks.

The complete Manjaro archive also passed disposable-copy checks for integrity, unchanged unrelated bytes, and repeated execution. The automated suite was run on Manjaro with Python `3.14.10`, including real temporary-file ACL tests. Release `v1.1.0` CI passed on Ubuntu `22.04` and `24.04`, including the existing Debian package build, payload verification, installation, trigger, and purge checks. This is automated helper/package validation, not a native ChatGPT runtime test on Ubuntu.

### Local container validation

The following results were verified from Docker test logs on 2026-11-30 using `bash scripts/test_distros.sh` against project version `1.1.0`:

| Container | Python | Result |
| --- | --- | --- |
| Debian GNU/Linux 13 (trixie), `debian:13-slim` | `3.13.5` | 48 tests passed |
| Fedora Linux 44, `fedora:44` | `3.14.10` | 48 tests passed |
| Arch Linux, `archlinux:base` | `3.14.10` | 48 tests passed |

These exercise synthetic archive patching/restoration, discovery, approval boundaries, and real ACLs on temporary ordinary files. They do not run the proprietary desktop app, access a physical TPM, or verify boot-time udev behavior. Image digests and summarized results are recorded in [the test snapshot](test-results/2026-11-30.json).

Tests cover both archive layouts, ownership policy, isolated state, discovery, confirmation boundaries, and reversible ACL changes on temporary files. No proprietary application archive is required by the test suite. Validation of these installations does not guarantee compatibility with every Linux packaging format or future app release.

If upstream removes this gate or changes the structural relationship, prefer leaving the official app intact until a new layout has been reviewed and covered by fixtures.
