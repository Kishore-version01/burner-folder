# Step-by-Step Manual Testing Guide

This guide walks through verifying every V0.2 feature and edge-case defense using the included `test_source_files/` directory.  
*(Generated `Burner*` folders, `.zip` archives, `session.json`, and `*.enc` payloads are ignored by `.gitignore`.)*

---

## 1. Safe-Mode Test (Non-Destructive)

Tests AES-256-GCM decryption, File Explorer launch, and the **BURNER REPORT** while keeping `payload/` intact for repeated runs.

1. From the repository root, create a 10-second Safe-Mode Burner:
   ```powershell
   python create_burner.py --source ./test_source_files --output ./Burner_SafeTest --timer 10 --safe
   ```
2. Launch it:
   ```powershell
   cd Burner_SafeTest
   python launcher.py
   ```
3. **Verify:**
   - Native File Explorer opens to `%TEMP%\burner_access_...` showing `credentials.json`, `mission.csv`, and `secret_notes.txt`.
   - At `0s` (or `Ctrl+C`), the temp folder is wiped, `BURNER REPORT` prints `Cleanup status : SUCCESS`, and `payload/` remains intact.
4. Return to root:
   ```powershell
   cd ..
   ```

---

## 2. Passphrase Mode (`--password`) + Permanent Burn + Tombstone

Tests **zero-key-on-disk** (`PBKDF2-HMAC-SHA256`, 600,000 iterations) and permanent self-destruction.

1. Create a password-protected 15-second Burner:
   ```powershell
   python create_burner.py --source ./test_source_files --output ./Burner_Secret --timer 15 --password
   ```
2. *(Optional)* Inspect `Burner_Secret/launcher.py` and confirm `EMBEDDED_KEY_HEX = ''`—no key is stored on disk.
3. Launch it:
   ```powershell
   cd Burner_Secret
   python launcher.py
   ```
4. Enter an **incorrect** password first to verify `[AUTH FAILED] Incorrect password or corrupted payload.`
5. Enter the **correct** password to unlock and start the 15-second window.
6. After expiration:
   - `%TEMP%`, `payload/`, and `session.json` are wiped.
   - `BURNER REPORT` includes `Cleanup status : SUCCESS` and `Payload status : WIPED`.
   - Re-running `python launcher.py` prints `BURNER FOLDER - STATUS: EXPIRED & DESTROYED` with the `Session ID`, `Expired At`, `Cleanup Status`, and `Payload Status`.
7. Return to root:
   ```powershell
   cd ..
   ```

---

## 3. Force-Kill Watchdog & `session.json` Crash Recovery

Tests the two-layer defense when `launcher.py` is terminated abruptly mid-countdown.

1. Create a 60-second Burner:
   ```powershell
   python create_burner.py --source ./test_source_files --output ./Burner_KillTest --timer 60
   ```
2. Launch it:
   ```powershell
   cd Burner_KillTest
   python launcher.py
   ```
3. **Test Layer 1 (Detached Watchdog):** Once File Explorer opens, close the terminal window (`X`). Within ~1 second, the detached watchdog detects the dead parent PID, purges `%TEMP%`, and burns `payload/`.
4. **Test Layer 2 (`session.json` Recovery):** Recreate `Burner_KillTest`, launch `launcher.py`, and in **Task Manager** use **End process tree** on Python (killing both `launcher.py` and the watchdog). Run `python launcher.py` again:
   - It detects the interrupted `ACTIVE` session in `session.json`,
   - Purges the orphaned `%TEMP%` folder,
   - Resumes only the **remaining wall-clock seconds** (or burns immediately with `RECOVERY_BURNED` if `expires_at` has passed).

---

## 4. Locked-File Deferred Reaper (Windows `WinError 32`)

Tests what happens when an external application (like Excel) holds an exclusive file lock past the countdown.

1. Create and launch a 10-second Burner (`--safe` or permanent burn).
2. Open `mission.csv` in **Microsoft Excel** while the countdown is running and leave it open.
3. When the countdown hits `0`:
   - `launcher.py` prints `[INFO] Deferred cleanup reaper armed: files will be purged automatically once closed.`
   - `BURNER REPORT` reports `Cleanup status : PARTIAL (DEFERRED_REAPER_ARMED)` (and `Payload status : WIPED` unless a payload file was also locked, in which case `Payload status : PARTIAL (REAPER_ARMED)`).
4. **Close Excel:** Within ~1 second, the remaining locked file and `%TEMP%\burner_access_...` directory disappear automatically.

---

## 5. One-Command `.zip` Export

```powershell
python create_burner.py --source ./test_source_files --output ./Burner_Share --timer 30 --password --zip
```

Produces `Burner_Share/` and a ready-to-share `Burner_Share.zip`.

---

## 6. Overwrite Safety & Recovery Hardening

1. **Output/source overlap:** try `--output` equal to, inside, or containing the source folder; the creator exits with `[ERROR]` and leaves the source untouched.
2. **Existing output:** re-running the same `--output` without `--force` fails with an `already exists` error; adding `--force` wipes the folder and regenerates it cleanly. Pointing `--output` at an existing file fails cleanly.
3. **Tampered `session.json`:** edit an `ACTIVE` session's `temp_dir` to point at another folder (e.g., a `victim` directory you create in `` `%TEMP%` ``). Every filename must remain `burner_access_*` directly under the OS temp directory, so the victim folder is untouched and a `[WARNING] Ignoring unsafe temp_dir` line is printed.
4. **Corrupt payload:** after creating a Burner, flip a byte in the **second** `.enc` file and launch it. Decryption aborts with `FAILED (DECRYPTION)`, the temp folder and `session.json` are removed, and `payload/` plus `launcher.py` remain intact.

---

## 7. Automated Verification

Install dev tooling once, then run the full lifecycle suite (locked-file tests run on Windows only and are skipped on macOS/Linux):

```powershell
pip install -r requirements-dev.txt
python -m pytest -v
```

Lint/format checks:

```powershell
ruff check .
ruff format --check .
pylint create_burner.py launcher_template.py tests/test_burner_lifecycle.py
```
