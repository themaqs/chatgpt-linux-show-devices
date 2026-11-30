# Changelog

## Unreleased

## 1.1.0

- Add a clone-and-run launcher with automatic discovery, read-only compatibility checks, and separate consent for optional TPM access.
- Support the reviewed two-chunk Rspack layout while retaining the original single-asset matcher.
- Add isolated recovery state for custom archive paths and explicit non-root owner trust.
- Make English the default README and provide Chinese, Persian, Russian, and Spanish translations.
- Add separate, opt-in TPM access tooling with a persistent per-user rule, guarded restoration, and temporary-file ACL tests; the default Debian package does not install it.
- Document passkey verification, expired enrollment challenges, and fresh-request recovery for `State mismatch`.

## 1.0.1

- First public source release with English and Simplified Chinese documentation.
- Debian companion package with automatic file-trigger reapplication.
- Atomic archive replacement, SHA-256 metadata updates, original backup retention, and guarded restoration.
- Compatibility checks for the known UI-only gate relationship.
- Synthetic archive tests and package lifecycle CI.
