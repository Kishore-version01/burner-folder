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
| **Tampered `session.json` on recovery** | Before deleting anything, recovery requires the JSON to be a dict and validates `temp_dir`: only a direct child of the OS temp directory named `burner_access_[A-Za-z0-9_]+` that is a real directory (not a symlink) is accepted. Unsafe values are ignored with a warning; malformed `ACTIVE` state fails closed (treated as expired). | A tampered `session.json` can still cause the intact payload to be burned (fail-closed) if the attacker has write access to the Burner folder; it cannot redirect deletion to arbitrary paths. |
| **Force-kill (`kill -9` / Task Manager) or power loss mid-session** | A detached **watchdog process** monitors the launcher PID and `expires_at`, purging `%TEMP%` and burning `payload/` on `SIGKILL`. On a healthy launcher, the watchdog is stopped and waited for before cleanup, and it only self-triggers on parent death or 10s past expiry, avoiding a race at countdown zero. If both processes are killed (or power is lost), `session.json` triggers cleanup on the next launch. | Requires `launcher.py` relaunch (or OS temp cleanup) only if power is lost or the watchdog itself is also killed. A hung launcher can keep the watchdog waiting up to the 10s grace period. |
| **Locked files during Windows cleanup** | `robust_rmtree` retries with `os.chmod(S_IWRITE)`. If an external app (e.g., Excel) still holds an exclusive lock (`WinError 32`), `launcher.py` spawns a detached **deferred reaper** (`PARTIAL (DEFERRED_REAPER_ARMED)`) that polls once per second until the handle closes and deletes `%TEMP%` automatically. The same reaper handles locked `payload/` files (report shows `Payload status : PARTIAL (REAPER_ARMED)`), and the watchdog retries in-process rather than exiting after one attempt. | While the external app remains open, that specific file stays readable by that app until closed (up to 1-hour reaper window). |
| **Path traversal in tampered `.enc` filenames** | `launcher.py` resolves `target_path` and verifies `is_relative_to(temp_dir)` before writing. | Blocked. |
| **Tampered/corrupt `.enc` file discovered mid-decryption** | Each file is authenticated by AES-GCM. If the first file fails authentication it counts as a wrong-password attempt (3 tries); a malformed blob aborts immediately. If a later file fails after some files were decrypted, the launcher aborts with `FAILED (DECRYPTION)`, clears the temp folder, and leaves `payload/` and `launcher.py` untouched. | A corrupt payload cannot be viewed, but intact files remain (by design) so a single damaged file does not destroy recoverable data. |
| **Copy-on-view / screenshots / RAM dump** | Out of scope (Local DRM Paradox). | A recipient with physical control of the machine can copy decrypted files or photograph the screen while the window is open. |
| **Forensic disk recovery** | Standard OS `unlink` / `rmtree` calls. | On unencrypted HDDs, unallocated blocks may remain recoverable without OS full-disk encryption (BitLocker/FileVault). |

## 3. What Happens When Things Go Wrong?
- **Wrong passphrase:** `AESGCM.decrypt` raises `InvalidTag` on the first payload file; up to 3 attempts are allowed before exiting without touching `payload/`. A malformed/truncated blob (bad nonce length, not hex, etc.) aborts immediately instead of consuming attempts.
- **Graceful abort (`Ctrl+C` / `SIGTERM`):** Immediately jumps to the `finally:` block, stops the watchdog, wipes `%TEMP%`, burns `payload/` and `launcher.py` (unless `--safe`), and prints the Burn Report with a `Payload status` line.
- **Corrupt/malformed `session.json`:** Bad JSON or a non-object value is ignored with a warning and the launcher proceeds as a fresh session. A syntactically valid `ACTIVE` state with a missing/invalid `expires_at` fails closed: it is treated as expired, the payload is burned (unless `--safe`), and a `RECOVERY_BURNED` report is printed.
- **Abrupt crash (`SIGKILL` / `TerminateProcess`):** A detached watchdog detects the dead parent PID within ~0.5s, purges `%TEMP%`, burns `payload/`, writes a full `WATCHDOG_BURNED` tombstone (session ID, timestamps, counts, payload status), and retries locked temp/payload removal once per second until successful or the 1-hour deadline. If power is lost or the watchdog is also killed, `session.json` remains in `ACTIVE` state so `check_interrupted_session()` cleans up on the next launch.
- **File locked by external app (e.g., Excel holding `mission.csv` past countdown):** `launcher.py` overwrites itself with a tombstone immediately, reports `PARTIAL (DEFERRED_REAPER_ARMED)`, and arms a detached deferred reaper that polls every `1.0s` until the user closes the external app, then deletes the remaining locked temp files. Locked payload files are reported as `Payload status : PARTIAL (REAPER_ARMED)` and cleaned by the same reaper.
