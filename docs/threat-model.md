# Threat Model — Burner Folder (Project BurntWood)

> **Positioning:** Burner is an experimental, local-first self-expiring file container—not a hardware-backed DRM system.

## 1. Assets Protected
- **Payload contents at rest** (`payload/*.enc`): Sensitive files prior to launch or after expiration.
- **Cryptographic key material**:
  - In **Passphrase Mode** (`--password`): Neither the passphrase nor the 256-bit AES key is ever written to disk.
  - In **Embedded Key Mode** (default): The 256-bit AES key is stored in `launcher.py` and overwritten with a tombstone upon expiration.

## 2. Adversary & Threat Scenarios

| Scenario | Protection | Residual Risk / Limitation |
|---|---|---|
| **Forgotten files on disk** | Automatic temp cleanup + payload wipe + tombstone overwrite. | None once cleanup succeeds. |
| **Static inspection of `launcher.py` before launch** | Passphrase mode (`--password`) uses PBKDF2-HMAC-SHA256 (600,000 iterations) + 16-byte random salt; no key on disk. | Embedded-key mode (without `--password`) intentionally trades this for zero-prompt convenience. |
| **Force-kill (`kill -9` / Task Manager) or power loss mid-session** | A detached **watchdog process** monitors the launcher PID and `expires_at`, immediately purging `%TEMP%` and burning `payload/` on `SIGKILL`. If both processes are killed (or power is lost), `session.json` triggers cleanup on the next launch. | Requires `launcher.py` relaunch (or OS temp cleanup) only if power is lost or the watchdog itself is also killed. |
| **Locked files during Windows cleanup** | `robust_rmtree` retries with `os.chmod(S_IWRITE)`. If an external app (e.g., Excel) still holds an exclusive lock (`WinError 32`), `launcher.py` spawns a detached **deferred temp reaper** (`PARTIAL (DEFERRED_REAPER_ARMED)`) that polls until the handle closes and deletes `%TEMP%` automatically. | While the external app remains open, that specific temp file stays readable by that app until closed (up to 1-hour reaper window). |
| **Path traversal in tampered `.enc` filenames** | `launcher.py` resolves `target_path` and verifies `is_relative_to(temp_dir)` before writing. | Blocked. |
| **Copy-on-view / screenshots / RAM dump** | Out of scope (Local DRM Paradox). | A recipient with physical control of the machine can copy decrypted files or photograph the screen while the window is open. |
| **Forensic disk recovery** | Standard OS `unlink` / `rmtree` calls. | On unencrypted HDDs, unallocated blocks may remain recoverable without OS full-disk encryption (BitLocker/FileVault). |

## 3. What Happens When Things Go Wrong?
- **Wrong passphrase:** `AESGCM.decrypt` raises `InvalidTag` on the first payload file; up to 3 attempts are allowed before exiting without touching `payload/`.
- **Graceful abort (`Ctrl+C` / `SIGTERM`):** Immediately jumps to the `finally:` block, wipes `%TEMP%`, burns `payload/` (unless `--safe`), and prints the Burn Report.
- **Abrupt crash (`SIGKILL` / `TerminateProcess`):** A detached watchdog detects the dead parent PID within ~0.5s, purges `%TEMP%`, burns `payload/`, and writes a `WATCHDOG_BURNED` tombstone. If power is lost or the watchdog is also killed, `session.json` remains in `ACTIVE` state so `check_interrupted_session()` cleans up on the next launch.
- **File locked by external app (e.g., Excel holding `mission.csv` past countdown):** `payload/` and `launcher.py` burn immediately, and a detached deferred reaper polls `%TEMP%` every `1.0s` until the user closes the external app, then deletes the remaining locked file and temp directory automatically.
