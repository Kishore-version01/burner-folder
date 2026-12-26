# Security Policy

> **Reminder:** Burner Folder (Project BurntWood) is an experimental, local-first proof-of-concept—not a hardened DRM or military-grade secure-deletion system.

## Supported Versions

| Version | Supported |
| --- | --- |
| `0.2.x` | Yes |
| `< 0.2.0` | No |

## Reporting a Vulnerability

If you discover a security vulnerability in Burner Folder, **please do not report it through a public GitHub issue**.

Instead, use **GitHub Private Vulnerability Reporting**:

1. Go to the repository's **Security** tab on GitHub.
2. Click **Report a vulnerability**.
3. Include:
   - A clear description of the issue and its potential impact.
   - Steps to reproduce or a minimal proof of concept.
   - Your OS, Python version, and `cryptography` version.

### What to Expect

- **Acknowledgment:** Within 48–72 hours.
- **Triage & Fix:** If the issue is confirmed and in scope, we will work on a fix and coordinate disclosure before publishing a release.

## In Scope vs. Out of Scope

Please review [docs/threat-model.md](docs/threat-model.md) before reporting.

**In scope:**
- Cryptographic implementation flaws in AES-256-GCM encryption/decryption or PBKDF2-HMAC-SHA256 key derivation.
- Path traversal or arbitrary file deletion (e.g., via tampered `.enc` filenames or tampered `session.json`).
- Bypasses of the watchdog, deferred reaper, or tombstone overwrite guarantees beyond documented limits.
- Unintended leakage of passphrases, keys, or plaintext contents into logs or `session.json`.

**Out of scope (known fundamental limitations):**
- Copy-on-view, screenshots, screen recording, or photographing displayed files (the Local DRM Paradox).
- Inspection of `launcher.py` before launch in default **Embedded Key Mode** (use `--password` for zero-key-on-disk).
- Forensic recovery of deleted files from unencrypted storage media or RAM dumps.
- Power loss or simultaneous termination of both `launcher.py` and the watchdog prior to next launch.
- Environment variable exposure when users opt into `BURNER_PASSWORD`.

## Responsible Use

This project is intended strictly for **lawful, authorized, educational, and research purposes**. It must not be used for malicious activity (such as unauthorized file encryption/deletion, extortion, evidence destruction, or malware delivery). Issues or requests seeking to repurpose the tool for abuse or evasion will be closed without support.
