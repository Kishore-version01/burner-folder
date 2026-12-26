"""Template for generated Burner launchers: decrypt, count down, and self-destruct."""

import getpass
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# ==============================================================================
# CONFIGURATION (Configured by Burner Creator)
# ==============================================================================
REQUIRE_PASSWORD = __REQUIRE_PASSWORD__  # pylint: disable=undefined-variable
EMBEDDED_KEY_HEX = __EMBEDDED_KEY_HEX__  # pylint: disable=undefined-variable
SALT_HEX = __SALT_HEX__  # pylint: disable=undefined-variable
PBKDF2_ITERATIONS = __PBKDF2_ITERATIONS__  # pylint: disable=undefined-variable
COUNTDOWN_SECONDS = __COUNTDOWN_SECONDS__  # pylint: disable=undefined-variable
BURN_AFTER_READING = __BURN_AFTER_READING__  # pylint: disable=undefined-variable
CREATED_AT = __CREATED_AT__  # pylint: disable=undefined-variable
# ==============================================================================

NONCE_SIZE = 12


def utc_now() -> datetime:
    """Return the current time as an aware UTC datetime."""
    return datetime.now(timezone.utc)


def format_ts(dt: datetime) -> str:
    """Format an aware datetime as a UTC timestamp string."""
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
    opener_kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    try:
        if system_name.startswith("win"):
            os.startfile(folder_path)
        elif system_name == "darwin":
            # Fire-and-forget: do not wait for the file manager to exit.
            subprocess.Popen(["open", str(folder_path)], **opener_kwargs)  # pylint: disable=consider-using-with
        else:
            subprocess.Popen(["xdg-open", str(folder_path)], **opener_kwargs)  # pylint: disable=consider-using-with
        print("[SUCCESS] File explorer launched.")
    except Exception as e:  # pylint: disable=broad-exception-caught
        print(f"[WARNING] Could not open file explorer automatically: {e}")
        print(f"[INFO] You can inspect the folder manually at: {folder_path}")


def handle_remove_readonly(func, path, _exc_info):
    """Error handler for shutil.rmtree to handle read-only or locked files on Windows."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def robust_rmtree(target: Path, retries: int = 5, delay: float = 0.4) -> bool:
    """Attempts to remove a directory tree, handling Windows file locks gracefully."""
    if not target.exists():
        return True
    if target.is_file() or target.is_symlink():
        try:
            target.unlink()
        except OSError:
            pass
        return not target.exists()
    for attempt in range(retries):
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(target, onexc=handle_remove_readonly)
            else:
                shutil.rmtree(target, onerror=handle_remove_readonly)  # pylint: disable=deprecated-argument
        except OSError:
            pass
        if not target.exists():
            return True
        if attempt < retries - 1:
            time.sleep(delay)
    shutil.rmtree(target, ignore_errors=True)
    return not target.exists()


def stop_watchdog(proc: subprocess.Popen | None) -> None:
    """Stops the watchdog process and waits for it so it cannot race cleanup."""
    if proc is None:
        return
    try:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    except Exception:  # pylint: disable=broad-exception-caught
        pass


def write_tombstone(launcher_path: Path, report_summary: dict):
    """Overwrites launcher.py to eradicate keys/salts and leave an audit tombstone."""
    tombstone_lines = [
        "# ==============================================================================",
        "# BURNER FOLDER - PERMANENTLY EXPIRED",
        "# ==============================================================================",
        f"BURN_REPORT = {report_summary!r}",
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
        "    print(f\"Payload Status : {BURN_REPORT.get('payload_status', 'N/A')}\")",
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
    print(f" Payload status        : {report.get('payload_status', 'N/A')}")
    print("-" * 65)
    print(" [ SESSION TERMINATED ]")
    print("-" * 65)


def execute_permanent_burn(
    base_dir: Path, payload_dir: Path, session_file: Path, report: dict
) -> bool:
    """Wipes encrypted payload, session state, cache, and overwrites launcher.py."""
    print()
    print("#" * 65)
    print(" [SELF-DESTRUCT] EXECUTING ONE-TIME PERMANENT BURN")
    print("#" * 65)
    payload_wiped = robust_rmtree(payload_dir)
    robust_rmtree(base_dir / "__pycache__")
    session_removed = True
    if session_file.exists():
        try:
            session_file.unlink()
        except OSError:
            session_removed = False
    if payload_wiped and session_removed:
        report["payload_status"] = "WIPED"
        print("  [OK] Payload, session state, and cache wiped.")
    else:
        report["payload_status"] = "PARTIAL"
        if not payload_wiped:
            print("  [WARNING] Some payload files could not be removed (locked or read-only).")
            if spawn_deferred_reaper([payload_dir]) is not None:
                report["payload_status"] = "PARTIAL (REAPER_ARMED)"
        if not session_removed:
            print("  [WARNING] Could not remove session state file.")

    try:
        write_tombstone(Path(__file__), report)
        print("  [OK] Cryptographic material erased; tombstone written.")
    except Exception as e:  # pylint: disable=broad-exception-caught
        print(f"  [WARNING] Could not overwrite launcher.py: {e}")

    if payload_wiped and session_removed:
        print("  [INFO] Folder remains intact, but all data is permanently unrecoverable.")
    else:
        print(
            "  [WARNING] Key material was tombstoned, but some payload/session "
            "files remain on disk."
        )
    return payload_wiped and session_removed


ORPHAN_TEMP_PATTERN = re.compile(r"^burner_access_[A-Za-z0-9_]+$")


def resolve_safe_orphan_temp_dir(raw_value) -> Path | None:
    """Returns a validated orphan temp directory path, or None if unsafe/missing."""
    if not isinstance(raw_value, str) or not raw_value:
        return None
    # Extract just the final path component; session.json stores the full temp path.
    name = Path(raw_value).name
    if not name or name in (".", "..") or not ORPHAN_TEMP_PATTERN.fullmatch(name):
        return None
    temp_root = Path(tempfile.gettempdir()).resolve()
    candidate = temp_root / name
    # Reject symlinks before resolve: resolve() follows symlinks, so checking
    # resolved.is_symlink() afterwards would inspect the target, not the link.
    if candidate.is_symlink():
        return None
    try:
        resolved = candidate.resolve()
    except OSError:
        return None
    if resolved.parent != temp_root or not resolved.is_dir():
        return None
    return resolved


def _state_int(state: dict, key: str) -> int:
    value = state.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _state_str(state: dict, key: str, default: str = "UNKNOWN") -> str:
    value = state.get(key)
    return value if isinstance(value, str) and value else default


def check_interrupted_session(base_dir: Path, payload_dir: Path, session_file: Path):
    """Detects and cleans up an interrupted session from a prior crash/kill."""
    if not session_file.exists():
        return None

    try:
        state = json.loads(session_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("[WARNING] Could not read session state; ignoring it.")
        return None

    if not isinstance(state, dict) or state.get("status") != "ACTIVE":
        return None

    print("[RECOVERY] Interrupted active session detected from previous run!")
    orphaned_path = resolve_safe_orphan_temp_dir(state.get("temp_dir"))
    temp_cleaned = True
    if state.get("temp_dir") and orphaned_path is None:
        print("[WARNING] Ignoring unsafe temp_dir entry in session state.")
    if orphaned_path is not None and orphaned_path.exists():
        print(f"[RECOVERY] Purging orphaned temporary folder: {orphaned_path}")
        temp_cleaned = robust_rmtree(orphaned_path)
        if not temp_cleaned:
            print("[WARNING] Orphaned temporary folder is locked.")

    now = utc_now()
    expires_at = None
    corrupt_state = False
    raw_expires = state.get("expires_at")
    try:
        if not isinstance(raw_expires, str):
            raise ValueError("missing expires_at")
        expires_at = datetime.fromisoformat(raw_expires)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        corrupt_state = True

    remaining = (
        0 if corrupt_state or expires_at is None else int((expires_at - now).total_seconds())
    )

    if corrupt_state:
        print("[WARNING] Session state is malformed; treating the interrupted session as expired.")

    if remaining <= 0:
        print("[RECOVERY] Previous session already passed its wall-clock expiration.")
        cleanup_status = "RECOVERY_BURNED" if temp_cleaned else "PARTIAL"
        if not temp_cleaned and orphaned_path is not None and orphaned_path.exists():
            if spawn_deferred_reaper([orphaned_path]) is not None:
                cleanup_status = "PARTIAL (DEFERRED_REAPER_ARMED)"
        report = {
            "session_id": _state_str(state, "session_id"),
            "created_at": CREATED_AT,
            "activated_at": _state_str(state, "activated_at"),
            "expired_at": format_ts(now),
            "files_processed": _state_int(state, "files_processed"),
            "directories_processed": _state_int(state, "directories_processed"),
            "cleanup_status": cleanup_status,
        }
        if BURN_AFTER_READING:
            execute_permanent_burn(base_dir, payload_dir, session_file, report)
        else:
            report["payload_status"] = "INTACT"
            try:
                session_file.unlink(missing_ok=True)
            except OSError:
                pass
        print_burn_report(report)
        sys.exit(0)

    if not temp_cleaned and orphaned_path is not None and orphaned_path.exists():
        if spawn_deferred_reaper([orphaned_path]) is not None:
            print("[WARNING] Deferred cleanup reaper armed for locked orphan folder.")
    print(f"[RECOVERY] Resuming remaining wall-clock window: {remaining}s")
    return {
        "session_id": _state_str(state, "session_id"),
        "activated_at": _state_str(state, "activated_at"),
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

    try:
        salt = bytes.fromhex(SALT_HEX)
    except ValueError:
        print("[ERROR] Configured salt is malformed.")
        sys.exit(1)
    sample_blob = enc_files[0].read_bytes()
    max_attempts = 3
    env_password = os.environ.get("BURNER_PASSWORD") or None

    for attempt in range(1, max_attempts + 1):
        prompt_text = f"Enter access password ({attempt}/{max_attempts}): "
        password = env_password if env_password is not None else getpass.getpass(prompt_text)

        candidate_key = derive_key_from_password(password, salt, PBKDF2_ITERATIONS)
        try:
            decrypt_bytes(sample_blob, candidate_key)
            return candidate_key
        except InvalidTag:
            print("[AUTH FAILED] Incorrect password or corrupted payload.")
            if env_password is not None:
                sys.exit(1)
        except ValueError as exc:
            print(f"[ERROR] Encrypted payload is malformed: {exc}")
            sys.exit(1)

    print("[ERROR] Maximum password attempts exceeded. Access denied.")
    sys.exit(1)


# Watchdog config passed as explicit args; dataclass refactor deferred.
# pylint: disable=too-many-arguments, too-many-positional-arguments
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
import json, os, shutil, stat, sys, time
from pathlib import Path

ppid = int(sys.argv[1])
base_dir = Path(sys.argv[2])
temp_dir = Path(sys.argv[3])
session_file = Path(sys.argv[4])
launcher_path = Path(sys.argv[5])
expires_at = float(sys.argv[6])
burn = sys.argv[7] == "1"
session_id = sys.argv[8]
reaper_deadline_seconds = 3600
grace_seconds = 10.0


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


def _on_rm_error(func, path, exc_info):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def remove_tree(path):
    if not path.exists():
        return True
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=_on_rm_error)
        else:
            shutil.rmtree(path, onerror=_on_rm_error)
    except Exception:
        pass
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    return not path.exists()


def read_state():
    try:
        data = json.loads(session_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_tombstone(report):
    lines = [
        "# BURNER FOLDER - PERMANENTLY EXPIRED (WATCHDOG RECOVERY)",
        "BURN_REPORT = " + repr(report),
        "",
        "if __name__ == '__main__':",
        "    print('=' * 65)",
        "    print(' BURNER FOLDER - STATUS: EXPIRED & DESTROYED (Watchdog Cleanup)')",
        "    print('=' * 65)",
        "    print('This Burner Folder has already self-destructed.')",
        "    print('Session ID     : ' + str(BURN_REPORT.get('session_id', 'N/A')))",
        "    print('Expired At     : ' + str(BURN_REPORT.get('expired_at', 'N/A')))",
        "    print('Cleanup Status : ' + str(BURN_REPORT.get('cleanup_status', 'N/A')))",
        "    print('Payload Status : ' + str(BURN_REPORT.get('payload_status', 'N/A')))",
        "    print('=' * 65)",
        "",
    ]
    try:
        launcher_path.write_text("\\n".join(lines), encoding="utf-8")
    except Exception:
        pass


while True:
    if not session_file.exists():
        break
    alive = pid_alive(ppid)
    triggered = not alive or time.time() >= expires_at + grace_seconds
    if not triggered:
        time.sleep(0.4)
        continue
    time.sleep(0.25)
    if not session_file.exists():
        break
    state = read_state()
    stored_session_id = state.get("session_id")
    report = {
        "session_id": stored_session_id if isinstance(stored_session_id, str) and stored_session_id else session_id,
        "created_at": state.get("created_at", "N/A"),
        "activated_at": state.get("activated_at", "N/A"),
        "expired_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "files_processed": state.get("files_processed", 0),
        "directories_processed": state.get("directories_processed", 0),
        "cleanup_status": "WATCHDOG_BURNED" if burn else "WATCHDOG_CLEANED",
        "payload_status": "INTACT" if not burn else "WIPED",
    }
    reaper_targets = []
    if not remove_tree(temp_dir) and temp_dir.exists():
        reaper_targets.append(temp_dir)
    if burn:
        payload_dir = base_dir / "payload"
        payload_ok = remove_tree(payload_dir)
        remove_tree(base_dir / "__pycache__")
        if not payload_ok and payload_dir.exists():
            report["payload_status"] = "PARTIAL (REAPER_ARMED)"
            reaper_targets.append(payload_dir)
        else:
            report["payload_status"] = "WIPED"
        try:
            session_file.unlink(missing_ok=True)
        except OSError:
            pass
        write_tombstone(report)
    else:
        try:
            session_file.unlink(missing_ok=True)
        except OSError:
            pass
    if reaper_targets:
        deadline = time.time() + reaper_deadline_seconds
        while reaper_targets and time.time() < deadline:
            reaper_targets = [target for target in reaper_targets if target.exists()]
            if not reaper_targets:
                break
            for target in reaper_targets:
                remove_tree(target)
            time.sleep(1.0)
    break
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
    except OSError:
        return None


def spawn_deferred_reaper(
    targets: list[Path], timeout_seconds: int = 3600
) -> subprocess.Popen | None:
    """Spawns a detached reaper to delete locked files once external apps (e.g. Excel) close."""
    reaper_code = """
import os, shutil, stat, sys, time
from pathlib import Path

paths = [Path(p) for p in sys.argv[1:-1]]
deadline = time.time() + int(sys.argv[-1])


def _on_rm_error(func, path, exc_info):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def remove_tree(path):
    if not path.exists():
        return True
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=_on_rm_error)
        else:
            shutil.rmtree(path, onerror=_on_rm_error)
    except Exception:
        pass
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    return not path.exists()


while time.time() < deadline:
    remaining = [p for p in paths if p.exists()]
    if not remaining:
        break
    for target in remaining:
        remove_tree(target)
    if all(not p.exists() for p in paths):
        break
    time.sleep(1.0)
"""
    cmd = [sys.executable, "-c", reaper_code, *[str(p) for p in targets], str(timeout_seconds)]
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
    except OSError:
        return None


# main() is a single linear lifecycle; refactoring deferred.
# pylint: disable=too-many-locals, too-many-statements, too-many-branches
def main():
    """Runs the Burner launcher lifecycle: recover, decrypt, count down, clean up."""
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
    abort_without_burn = False
    abort_status = "FAILED"

    # Handle SIGTERM gracefully
    def _handle_sigterm(signum, frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, _handle_sigterm)

    try:
        # Persist active session state (no sensitive paths/contents) before decrypting
        session_state = {
            "session_id": session_id,
            "status": "ACTIVE",
            "created_at": CREATED_AT,
            "activated_at": activated_at_str,
            "expires_at": expires_at.isoformat(),
            "temp_dir": str(temp_dir),
            "files_processed": len(enc_files),
            "directories_processed": 0,
        }
        try:
            session_file.write_text(json.dumps(session_state, indent=2), encoding="utf-8")
        except OSError as exc:
            abort_without_burn = True
            abort_status = "FAILED (SESSION_STATE)"
            print(f"\n[ERROR] Could not write session state: {exc}")

        if not abort_without_burn:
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
            try:
                resolved_temp = temp_dir.resolve()
                for enc_file in enc_files:
                    rel_enc = enc_file.relative_to(payload_dir)
                    # Strip .enc suffix while preserving relative subdirectory structure
                    name = rel_enc.name
                    rel_original = (
                        rel_enc.with_name(name[:-4]) if name.endswith(".enc") else rel_enc
                    )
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
            except (InvalidTag, ValueError, OSError) as exc:
                abort_without_burn = True
                abort_status = "FAILED (DECRYPTION)"
                print(f"\n[ERROR] Payload processing failed: {exc}")

        if not abort_without_burn:
            open_folder_in_explorer(temp_dir)

            print()
            print(f"[SESSION] ID: {session_id} | Ephemeral access window active!")
            print(f"[TIMER] Files will be permanently deleted in {countdown} seconds.")
            if BURN_AFTER_READING:
                print(
                    "[NOTICE] SELF-DESTRUCT ACTIVE: Payload files and key material "
                    "will be destroyed."
                )
            print("[TIMER] Press Ctrl+C at any time to self-destruct immediately.")
            print()

            for remaining in range(countdown, 0, -1):
                sys.stdout.write(
                    f"\r==> Time remaining: {remaining:3d}s [Files active in temp folder] "
                )
                sys.stdout.flush()
                time.sleep(1)

            print("\n\n[TIMER] Countdown reached 0. Initiating self-destruction sequence...")

    except KeyboardInterrupt:
        print("\n\n[USER ABORT] Interrupt received. Initiating early self-destruction...")
    finally:
        # Drop key reference from local scope
        key = b""
        stop_watchdog(watchdog_proc)
        print(f"[CLEANUP] Deleting temporary decrypted folder: {temp_dir}")
        time.sleep(0.3)

        if robust_rmtree(temp_dir):
            if abort_without_burn:
                cleanup_status = abort_status
            else:
                cleanup_status = "SUCCESS"
                print("[SUCCESS] Temporary decrypted files were destroyed from disk.")
        else:
            reaper_armed = spawn_deferred_reaper([temp_dir]) is not None
            if abort_without_burn:
                cleanup_status = f"{abort_status}; REAPER_ARMED" if reaper_armed else abort_status
            else:
                cleanup_status = "PARTIAL (DEFERRED_REAPER_ARMED)" if reaper_armed else "PARTIAL"
            print("[WARNING] Some temp files are locked by another application (e.g. Excel).")
            if reaper_armed:
                print(
                    "[INFO] Deferred cleanup reaper armed: files will be purged "
                    "automatically once closed."
                )

        report = {
            "session_id": session_id,
            "created_at": CREATED_AT,
            "activated_at": activated_at_str,
            "expired_at": format_ts(utc_now()),
            "files_processed": files_processed,
            "directories_processed": len(created_dirs),
            "cleanup_status": cleanup_status,
        }

        if abort_without_burn:
            report["payload_status"] = "INTACT (NOT BURNED)"
            try:
                session_file.unlink(missing_ok=True)
            except OSError:
                pass
            print("[STATUS] Payload and launcher were left untouched after the error.")
        elif BURN_AFTER_READING:
            execute_permanent_burn(base_dir, payload_dir, session_file, report)
        else:
            report["payload_status"] = "INTACT"
            try:
                session_file.unlink(missing_ok=True)
            except OSError:
                pass
            print(f"[STATUS] launcher.py: Untouched ({Path(__file__).name})")
            count = len(list(payload_dir.rglob("*.enc")))
            print(f"[STATUS] payload/: Intact with {count} ciphertext file(s).")

        print_burn_report(report)

    if abort_without_burn:
        sys.exit(1)


if __name__ == "__main__":
    main()
