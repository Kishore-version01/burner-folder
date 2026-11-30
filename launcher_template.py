import os
import sys
import json
import time
import uuid
import shutil
import stat
import signal
import getpass
import tempfile
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# ==============================================================================
# CONFIGURATION (Configured by Burner Creator)
# ==============================================================================
REQUIRE_PASSWORD = __REQUIRE_PASSWORD__
EMBEDDED_KEY_HEX = __EMBEDDED_KEY_HEX__
SALT_HEX = __SALT_HEX__
PBKDF2_ITERATIONS = __PBKDF2_ITERATIONS__
COUNTDOWN_SECONDS = __COUNTDOWN_SECONDS__
BURN_AFTER_READING = __BURN_AFTER_READING__
CREATED_AT = __CREATED_AT__
# ==============================================================================

NONCE_SIZE = 12


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def format_ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def derive_key_from_password(password: str, salt: bytes, iterations: int) -> bytes:
    """Derives a 256-bit AES key from a passphrase using PBKDF2-HMAC-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(password.encode("utf-8"))


def decrypt_bytes(blob: bytes, key: bytes) -> bytes:
    """Decrypts [12-byte nonce][AES-256-GCM ciphertext + tag]."""
    if len(blob) <= NONCE_SIZE:
        raise ValueError("Encrypted payload is truncated or malformed.")
    nonce = blob[:NONCE_SIZE]
    ciphertext = blob[NONCE_SIZE:]
    return AESGCM(key).decrypt(nonce, ciphertext, None)


def open_folder_in_explorer(folder_path: Path):
    """Opens the specified folder in the native OS file explorer."""
    if os.environ.get("BURNER_NO_EXPLORER") == "1":
        print(f"[INFO] Explorer auto-open suppressed (BURNER_NO_EXPLORER=1): {folder_path}")
        return

    system_name = sys.platform
    print(f"[ACTION] Opening folder in OS file explorer ({system_name})...")
    try:
        if system_name.startswith("win"):
            os.startfile(folder_path)
        elif system_name == "darwin":
            subprocess.Popen(["open", str(folder_path)])
        else:
            subprocess.Popen(["xdg-open", str(folder_path)])
        print("[SUCCESS] File explorer launched.")
    except Exception as e:
        print(f"[WARNING] Could not open file explorer automatically: {e}")
        print(f"[INFO] You can inspect the folder manually at: {folder_path}")


def handle_remove_readonly(func, path, exc_info):
    """Error handler for shutil.rmtree to handle read-only or locked files on Windows."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def robust_rmtree(target: Path, retries: int = 5, delay: float = 0.4) -> bool:
    """Attempts to remove a directory tree, handling Windows file locks gracefully."""
    if not target.exists():
        return True
    for _ in range(retries):
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(target, onexc=handle_remove_readonly)
            else:
                shutil.rmtree(target, onerror=handle_remove_readonly)
            if not target.exists():
                return True
        except Exception:
            time.sleep(delay)
    shutil.rmtree(target, ignore_errors=True)
    return not target.exists()


def write_tombstone(launcher_path: Path, report_summary: dict):
    """Overwrites launcher.py to eradicate keys/salts and leave an audit tombstone."""
    tombstone_lines = [
        "# ==============================================================================",
        "# BURNER FOLDER - PERMANENTLY EXPIRED",
        "# ==============================================================================",
        f"BURN_REPORT = {repr(report_summary)}",
        "",
        "if __name__ == '__main__':",
        "    print('=' * 65)",
        "    print(' BURNER FOLDER - STATUS: EXPIRED & DESTROYED')",
        "    print('=' * 65)",
        "    print('This Burner Folder has already self-destructed.')",
        "    print('All payload files and cryptographic material were destroyed.')",
        "    print(f\"Session ID     : {BURN_REPORT.get('session_id', 'N/A')}\")",
        "    print(f\"Expired At     : {BURN_REPORT.get('expired_at', 'N/A')}\")",
        "    print(f\"Cleanup Status : {BURN_REPORT.get('cleanup_status', 'N/A')}\")",
        "    print('=' * 65)",
        "",
    ]
    with open(launcher_path, "w", encoding="utf-8") as f:
        f.write("\n".join(tombstone_lines))


def print_burn_report(report: dict):
    """Prints a non-sensitive lifecycle audit report."""
    print()
    print("-" * 65)
    print(" BURNER REPORT")
    print("-" * 65)
    print(f" Session ID            : {report['session_id']}")
    print(f" Created               : {report['created_at']}")
    print(f" Activated             : {report['activated_at']}")
    print(f" Expired               : {report['expired_at']}")
    print(f" Files processed       : {report['files_processed']}")
    print(f" Directories processed : {report['directories_processed']}")
    print(f" Cleanup status        : {report['cleanup_status']}")
    print("-" * 65)
    print(" [ SESSION TERMINATED ]")
    print("-" * 65)


def execute_permanent_burn(base_dir: Path, payload_dir: Path, session_file: Path, report: dict):
    """Wipes encrypted payload, session state, cache, and overwrites launcher.py."""
    print()
    print("#" * 65)
    print(" [SELF-DESTRUCT] EXECUTING ONE-TIME PERMANENT BURN")
    print("#" * 65)
    shutil.rmtree(payload_dir, ignore_errors=True)
    shutil.rmtree(base_dir / "__pycache__", ignore_errors=True)
    if session_file.exists():
        try:
            session_file.unlink()
        except Exception:
            pass
    print("  [OK] Payload, session state, and cache wiped.")

    try:
        write_tombstone(Path(__file__), report)
        print("  [OK] Cryptographic material erased; tombstone written.")
    except Exception as e:
        print(f"  [WARNING] Could not overwrite launcher.py: {e}")

    print("  [INFO] Folder remains intact, but all data is permanently unrecoverable.")


def check_interrupted_session(base_dir: Path, payload_dir: Path, session_file: Path):
    """Detects and cleans up an interrupted session from a prior crash/kill."""
    if not session_file.exists():
        return None

    try:
        state = json.loads(session_file.read_text(encoding="utf-8"))
    except Exception:
        return None

    if state.get("status") != "ACTIVE":
        return None

    print("[RECOVERY] Interrupted active session detected from previous run!")
    orphaned_temp = state.get("temp_dir")
    temp_cleaned = True
    if orphaned_temp:
        orphaned_path = Path(orphaned_temp)
        if orphaned_path.exists():
            print(f"[RECOVERY] Purging orphaned temporary folder: {orphaned_path}")
            temp_cleaned = robust_rmtree(orphaned_path)

    now = utc_now()
    expires_at = datetime.fromisoformat(state["expires_at"])
    remaining = int((expires_at - now).total_seconds())

    if remaining <= 0:
        print("[RECOVERY] Previous session already passed its wall-clock expiration.")
        report = {
            "session_id": state.get("session_id", "UNKNOWN"),
            "created_at": CREATED_AT,
            "activated_at": state.get("activated_at", "UNKNOWN"),
            "expired_at": format_ts(now),
            "files_processed": state.get("files_processed", 0),
            "directories_processed": state.get("directories_processed", 0),
            "cleanup_status": "RECOVERY_BURNED" if temp_cleaned else "PARTIAL",
        }
        if BURN_AFTER_READING:
            execute_permanent_burn(base_dir, payload_dir, session_file, report)
        else:
            session_file.unlink(missing_ok=True)
        print_burn_report(report)
        sys.exit(0)

    print(f"[RECOVERY] Resuming remaining wall-clock window: {remaining}s")
    return {
        "session_id": state["session_id"],
        "activated_at": state["activated_at"],
        "expires_at": expires_at,
        "remaining_seconds": remaining,
    }


def obtain_decryption_key(enc_files: list) -> bytes:
    """Obtains the AES-256 key either from embedded config or via passphrase prompt."""
    if not REQUIRE_PASSWORD:
        if not EMBEDDED_KEY_HEX:
            print("[ERROR] No valid encryption key configured!")
            sys.exit(1)
        return bytes.fromhex(EMBEDDED_KEY_HEX)

    salt = bytes.fromhex(SALT_HEX)
    sample_blob = enc_files[0].read_bytes()
    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        prompt_text = f"Enter access password ({attempt}/{max_attempts}): "
        password = os.environ.get("BURNER_PASSWORD")
        if password is None:
            password = getpass.getpass(prompt_text)

        candidate_key = derive_key_from_password(password, salt, PBKDF2_ITERATIONS)
        try:
            decrypt_bytes(sample_blob, candidate_key)
            return candidate_key
        except InvalidTag:
            print("[AUTH FAILED] Incorrect password or corrupted payload.")
            if os.environ.get("BURNER_PASSWORD") is not None:
                sys.exit(1)

    print("[ERROR] Maximum password attempts exceeded. Access denied.")
    sys.exit(1)


def spawn_watchdog(
    parent_pid: int,
    base_dir: Path,
    temp_dir: Path,
    session_file: Path,
    launcher_path: Path,
    expires_epoch: float,
    burn_after_reading: bool,
    session_id: str,
) -> subprocess.Popen | None:
    """Spawns a detached watchdog process to clean up if the launcher is force-killed."""
    watchdog_code = """
import os, sys, time, shutil
from pathlib import Path

ppid = int(sys.argv[1])
base_dir = Path(sys.argv[2])
temp_dir = Path(sys.argv[3])
session_file = Path(sys.argv[4])
launcher_path = Path(sys.argv[5])
expires_at = float(sys.argv[6])
burn = sys.argv[7] == "1"
session_id = sys.argv[8]

def pid_alive(pid):
    if sys.platform.startswith("win"):
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok and code.value == STILL_ACTIVE)
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

while True:
    if not session_file.exists():
        break
    if not pid_alive(ppid) or time.time() >= expires_at:
        time.sleep(0.25)
        if not session_file.exists():
            break
        shutil.rmtree(temp_dir, ignore_errors=True)
        if burn:
            shutil.rmtree(base_dir / "payload", ignore_errors=True)
            shutil.rmtree(base_dir / "__pycache__", ignore_errors=True)
            session_file.unlink(missing_ok=True)
            tombstone = (
                "# BURNER FOLDER - PERMANENTLY EXPIRED (WATCHDOG RECOVERY)\\n"
                f"BURN_REPORT = {{'session_id': {session_id!r}, 'cleanup_status': 'WATCHDOG_BURNED'}}\\n"
                "if __name__ == '__main__':\\n"
                "    print('BURNER FOLDER - STATUS: EXPIRED & DESTROYED (Watchdog Cleanup)')\\n"
            )
            try:
                launcher_path.write_text(tombstone, encoding="utf-8")
            except Exception:
                pass
        else:
            session_file.unlink(missing_ok=True)
        break
    time.sleep(0.4)
"""
    cmd = [
        sys.executable,
        "-c",
        watchdog_code,
        str(parent_pid),
        str(base_dir),
        str(temp_dir),
        str(session_file),
        str(launcher_path),
        str(expires_epoch),
        "1" if burn_after_reading else "0",
        session_id,
    ]
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True

    try:
        return subprocess.Popen(cmd, **kwargs)
    except Exception:
        return None


def spawn_deferred_temp_reaper(temp_dir: Path, timeout_seconds: int = 3600) -> subprocess.Popen | None:
    """Spawns a detached reaper to delete locked temp files once external apps (e.g. Excel) close."""
    reaper_code = """
import sys, time, shutil
from pathlib import Path

temp_dir = Path(sys.argv[1])
deadline = time.time() + int(sys.argv[2])

while temp_dir.exists() and time.time() < deadline:
    shutil.rmtree(temp_dir, ignore_errors=True)
    if not temp_dir.exists():
        break
    time.sleep(1.0)
"""
    cmd = [sys.executable, "-c", reaper_code, str(temp_dir), str(timeout_seconds)]
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True

    try:
        return subprocess.Popen(cmd, **kwargs)
    except Exception:
        return None


def main():
    print("=" * 65)
    print(" BURNER FOLDER - LAUNCHER (AES-256-GCM)")
    print("=" * 65)

    base_dir = Path(__file__).resolve().parent
    payload_dir = base_dir / "payload"
    session_file = base_dir / "session.json"

    # 1. Crash & interruption recovery check
    resumed = check_interrupted_session(base_dir, payload_dir, session_file)

    if not payload_dir.exists() or not payload_dir.is_dir():
        print(f"[ERROR] Payload folder does not exist: {payload_dir}")
        sys.exit(1)

    enc_files = sorted(payload_dir.rglob("*.enc"))
    if not enc_files:
        print(f"[ERROR] No *.enc files found in {payload_dir}.")
        sys.exit(1)

    print(f"[INFO] Found {len(enc_files)} encrypted file(s) in payload/.")

    # 2. Authenticate / derive AES-256 key
    key = obtain_decryption_key(enc_files)

    # 3. Create ephemeral temp directory & record active session state
    temp_dir = Path(tempfile.mkdtemp(prefix="burner_access_"))
    print(f"[TEMP] Created ephemeral destination folder: {temp_dir}")

    now = utc_now()
    if resumed:
        session_id = resumed["session_id"]
        activated_at_str = resumed["activated_at"]
        expires_at = resumed["expires_at"]
        countdown = resumed["remaining_seconds"]
    else:
        session_id = uuid.uuid4().hex[:8].upper()
        activated_at_str = format_ts(now)
        expires_at = now + timedelta(seconds=COUNTDOWN_SECONDS)
        countdown = COUNTDOWN_SECONDS

    created_dirs = set()
    files_processed = 0
    cleanup_status = "PENDING"
    watchdog_proc = None

    # Handle SIGTERM gracefully
    def _handle_sigterm(signum, frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, _handle_sigterm)

    try:
        # Persist active session state (no sensitive paths/contents) before decrypting
        session_state = {
            "session_id": session_id,
            "status": "ACTIVE",
            "activated_at": activated_at_str,
            "expires_at": expires_at.isoformat(),
            "temp_dir": str(temp_dir),
            "files_processed": len(enc_files),
            "directories_processed": 0,
        }
        session_file.write_text(json.dumps(session_state, indent=2), encoding="utf-8")

        watchdog_proc = spawn_watchdog(
            parent_pid=os.getpid(),
            base_dir=base_dir,
            temp_dir=temp_dir,
            session_file=session_file,
            launcher_path=Path(__file__).resolve(),
            expires_epoch=expires_at.timestamp(),
            burn_after_reading=BURN_AFTER_READING,
            session_id=session_id,
        )

        print("[DECRYPT] Decrypting payload files into temp directory...")
        resolved_temp = temp_dir.resolve()
        for enc_file in enc_files:
            rel_enc = enc_file.relative_to(payload_dir)
            # Strip .enc suffix while preserving relative subdirectory structure
            rel_original = rel_enc.with_name(rel_enc.name[:-4]) if rel_enc.name.endswith(".enc") else rel_enc
            target_path = (temp_dir / rel_original).resolve()

            # Path traversal guard
            if not target_path.is_relative_to(resolved_temp):
                raise ValueError(f"Unsafe path detected in payload: {rel_enc}")

            if target_path.parent != resolved_temp:
                target_path.parent.mkdir(parents=True, exist_ok=True)
                created_dirs.add(target_path.parent)

            decrypted_data = decrypt_bytes(enc_file.read_bytes(), key)
            target_path.write_bytes(decrypted_data)
            files_processed += 1
            print(f"  [OK] Decrypted {rel_enc} -> {rel_original}")

        session_state["directories_processed"] = len(created_dirs)
        session_file.write_text(json.dumps(session_state, indent=2), encoding="utf-8")

        open_folder_in_explorer(temp_dir)

        print()
        print(f"[SESSION] ID: {session_id} | Ephemeral access window active!")
        print(f"[TIMER] Files will be permanently deleted in {countdown} seconds.")
        if BURN_AFTER_READING:
            print("[NOTICE] SELF-DESTRUCT ACTIVE: Payload files and key material will be destroyed.")
        print("[TIMER] Press Ctrl+C at any time to self-destruct immediately.")
        print()

        for remaining in range(countdown, 0, -1):
            sys.stdout.write(f"\r==> Time remaining: {remaining:3d}s [Files active in temp folder] ")
            sys.stdout.flush()
            time.sleep(1)

        print("\n\n[TIMER] Countdown reached 0. Initiating self-destruction sequence...")

    except KeyboardInterrupt:
        print("\n\n[USER ABORT] Interrupt received. Initiating early self-destruction...")
    finally:
        # Drop key reference from local scope
        key = b""
        print(f"[CLEANUP] Deleting temporary decrypted folder: {temp_dir}")
        time.sleep(0.3)

        if robust_rmtree(temp_dir):
            cleanup_status = "SUCCESS"
            print("[SUCCESS] Temporary decrypted files were destroyed from disk.")
        else:
            spawn_deferred_temp_reaper(temp_dir)
            cleanup_status = "PARTIAL (DEFERRED_REAPER_ARMED)"
            print("[WARNING] Some temp files are locked by another application (e.g. Excel).")
            print("[INFO] Deferred cleanup reaper armed: files will be purged automatically once closed.")

        report = {
            "session_id": session_id,
            "created_at": CREATED_AT,
            "activated_at": activated_at_str,
            "expired_at": format_ts(utc_now()),
            "files_processed": files_processed,
            "directories_processed": len(created_dirs),
            "cleanup_status": cleanup_status,
        }

        if BURN_AFTER_READING:
            execute_permanent_burn(base_dir, payload_dir, session_file, report)
        else:
            session_file.unlink(missing_ok=True)
            print(f"[STATUS] launcher.py: Untouched ({Path(__file__).name})")
            print(f"[STATUS] payload/: Intact with {len(list(payload_dir.rglob('*.enc')))} ciphertext file(s).")

        if watchdog_proc is not None:
            try:
                watchdog_proc.terminate()
            except Exception:
                pass

        print_burn_report(report)


if __name__ == "__main__":
    main()
