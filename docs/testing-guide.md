# Step-by-Step Manual Testing Guide

This guide walks through verifying every V0.2 feature and edge-case defense using the included `test_source_files/` directory.  
*(All generated `Burner_*` folders and `.zip` archives are ignored by `.gitignore`.)*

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
   - Re-running `python launcher.py` prints `BURNER FOLDER - STATUS: EXPIRED & DESTROYED` with the `Session ID`, `Expired At`, and `Cleanup Status`.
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
   - `BURNER REPORT` reports `Cleanup status : PARTIAL (DEFERRED_REAPER_ARMED)`.
4. **Close Excel:** Within ~1 second, the remaining locked file and `%TEMP%\burner_access_...` directory disappear automatically.

---

## 5. One-Command `.zip` Export

```powershell
python create_burner.py --source ./test_source_files --output ./Burner_Share --timer 30 --password --zip
```

Produces `Burner_Share/` and a ready-to-share `Burner_Share.zip`.

---

## 6. Automated Verification

Run the full lifecycle test suite covering all scenarios above:

```powershell
python -m pytest -v
```
