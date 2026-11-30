import json
import os
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
CREATE_BURNER = ROOT_DIR / "create_burner.py"


def run_cmd(args: list[str], cwd: Path, env_overrides: dict | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["BURNER_NO_EXPLORER"] = "1"
    if env_overrides:
        env.update(env_overrides)
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.fixture
def sample_source(tmp_path: Path) -> Path:
    src = tmp_path / "source_docs"
    (src / "nested" / "deep").mkdir(parents=True)
    (src / "root_secret.txt").write_text("top-level secret", encoding="utf-8")
    (src / "nested" / "config.json").write_text('{"token": "abc123"}', encoding="utf-8")
    (src / "nested" / "deep" / "binary.bin").write_bytes(b"\x00\x01\x02\xff\xfe")
    return src


def test_recursive_packaging_and_safe_mode(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Safe"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "1", "--safe"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 0, res.stderr

    # Verify nested encrypted files exist
    assert (burner_dir / "payload" / "root_secret.txt.enc").exists()
    assert (burner_dir / "payload" / "nested" / "config.json.enc").exists()
    assert (burner_dir / "payload" / "nested" / "deep" / "binary.bin.enc").exists()

    # Ciphertext must not contain plaintext
    assert b"top-level secret" not in (burner_dir / "payload" / "root_secret.txt.enc").read_bytes()

    # Run launcher in safe mode
    launch_res = run_cmd([str(burner_dir / "launcher.py")], cwd=burner_dir)
    assert launch_res.returncode == 0, launch_res.stderr
    assert "BURNER REPORT" in launch_res.stdout
    assert "Files processed       : 3" in launch_res.stdout
    assert "Directories processed : 2" in launch_res.stdout
    assert "Cleanup status        : SUCCESS" in launch_res.stdout

    # Payload and launcher should still exist in safe mode
    assert (burner_dir / "payload" / "nested" / "config.json.enc").exists()
    assert not (burner_dir / "session.json").exists()


def test_permanent_burn_and_tombstone(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Burn"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "1"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 0, res.stderr

    launch_res = run_cmd([str(burner_dir / "launcher.py")], cwd=burner_dir)
    assert launch_res.returncode == 0, launch_res.stderr
    assert "BURN REPORT" in launch_res.stdout or "BURNER REPORT" in launch_res.stdout
    assert "Cleanup status        : SUCCESS" in launch_res.stdout

    # Payload and session state must be wiped
    assert not (burner_dir / "payload").exists()
    assert not (burner_dir / "session.json").exists()

    # Launcher must be overwritten with tombstone (no key material)
    launcher_text = (burner_dir / "launcher.py").read_text(encoding="utf-8")
    assert "EMBEDDED_KEY_HEX" not in launcher_text
    assert "AESGCM" not in launcher_text

    # Subsequent run prints tombstone status
    second_run = run_cmd([str(burner_dir / "launcher.py")], cwd=burner_dir)
    assert second_run.returncode == 0
    assert "EXPIRED & DESTROYED" in second_run.stdout


def test_password_mode_zero_key_on_disk(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Pwd"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "1", "--password"],
        cwd=ROOT_DIR,
        env_overrides={"BURNER_PASSWORD": "correct-horse-battery-staple"},
    )
    assert res.returncode == 0, res.stderr

    # Zero-key-on-disk check
    launcher_text = (burner_dir / "launcher.py").read_text(encoding="utf-8")
    assert "EMBEDDED_KEY_HEX = ''" in launcher_text
    assert "REQUIRE_PASSWORD = True" in launcher_text

    # Wrong password must fail authentication
    bad_run = run_cmd(
        [str(burner_dir / "launcher.py")],
        cwd=burner_dir,
        env_overrides={"BURNER_PASSWORD": "wrong-password"},
    )
    assert bad_run.returncode != 0
    assert "AUTH FAILED" in bad_run.stdout

    # Payload must still exist after failed auth
    assert (burner_dir / "payload" / "root_secret.txt.enc").exists()

    # Correct password succeeds and burns
    good_run = run_cmd(
        [str(burner_dir / "launcher.py")],
        cwd=burner_dir,
        env_overrides={"BURNER_PASSWORD": "correct-horse-battery-staple"},
    )
    assert good_run.returncode == 0, good_run.stderr
    assert "Cleanup status        : SUCCESS" in good_run.stdout
    assert not (burner_dir / "payload").exists()


def test_crash_recovery_purges_orphaned_temp_and_burns(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Crash"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "10"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 0, res.stderr

    # Simulate an abrupt kill mid-session with leftover orphaned temp files
    orphaned_temp = tmp_path / "burner_access_orphaned"
    orphaned_temp.mkdir()
    (orphaned_temp / "leaked.txt").write_text("leftover", encoding="utf-8")

    past_expiry = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
    session_state = {
        "session_id": "DEAD1234",
        "status": "ACTIVE",
        "activated_at": "2026-01-01 00:00:00 UTC",
        "expires_at": past_expiry,
        "temp_dir": str(orphaned_temp),
        "files_processed": 3,
        "directories_processed": 2,
    }
    (burner_dir / "session.json").write_text(json.dumps(session_state), encoding="utf-8")

    recovery_run = run_cmd([str(burner_dir / "launcher.py")], cwd=burner_dir)
    assert recovery_run.returncode == 0, recovery_run.stderr
    assert "RECOVERY" in recovery_run.stdout
    assert "Cleanup status        : RECOVERY_BURNED" in recovery_run.stdout
    assert not orphaned_temp.exists()
    assert not (burner_dir / "payload").exists()


def test_zip_export_flag(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Zip"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "5", "--zip"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 0, res.stderr

    zip_path = tmp_path / "Burner_Zip.zip"
    assert zip_path.exists()

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert "Burner_Zip/launcher.py" in names
        assert "Burner_Zip/payload/root_secret.txt.enc" in names
        assert "Burner_Zip/payload/nested/config.json.enc" in names


def test_force_kill_watchdog_cleans_up_temp_and_burns(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Watchdog"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "15"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 0, res.stderr

    env = os.environ.copy()
    env["BURNER_NO_EXPLORER"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(burner_dir / "launcher.py")],
        cwd=str(burner_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    session_file = burner_dir / "session.json"
    temp_dir = None
    deadline = time.time() + 10
    while time.time() < deadline:
        if session_file.exists():
            try:
                state = json.loads(session_file.read_text(encoding="utf-8"))
                temp_dir = Path(state["temp_dir"])
                if temp_dir.exists() and any(temp_dir.rglob("*")):
                    break
            except Exception:
                pass
        time.sleep(0.1)

    assert temp_dir is not None and temp_dir.exists(), "Temp dir was not created in time"

    # Abruptly force-kill launcher.py (finally block cannot execute)
    proc.kill()
    proc.wait(timeout=5)

    # Detached watchdog should detect dead parent and purge temp + burn payload
    watchdog_deadline = time.time() + 6
    while time.time() < watchdog_deadline:
        if not temp_dir.exists() and not (burner_dir / "payload").exists() and not session_file.exists():
            break
        time.sleep(0.2)

    assert not temp_dir.exists(), "Watchdog failed to purge orphaned temp_dir after SIGKILL"
    assert not (burner_dir / "payload").exists(), "Watchdog failed to wipe payload after SIGKILL"
    assert not session_file.exists()
    assert "WATCHDOG_BURNED" in (burner_dir / "launcher.py").read_text(encoding="utf-8")


def test_locked_file_deferred_reaper_cleans_up_after_app_closes(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Locked"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "2"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 0, res.stderr

    env = os.environ.copy()
    env["BURNER_NO_EXPLORER"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(burner_dir / "launcher.py")],
        cwd=str(burner_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    session_file = burner_dir / "session.json"
    temp_dir = None
    locked_file = None
    deadline = time.time() + 10
    while time.time() < deadline:
        if session_file.exists():
            try:
                state = json.loads(session_file.read_text(encoding="utf-8"))
                temp_dir = Path(state["temp_dir"])
                candidate = temp_dir / "root_secret.txt"
                if candidate.exists():
                    locked_file = candidate
                    break
            except Exception:
                pass
        time.sleep(0.1)

    assert locked_file is not None and locked_file.exists()

    # Hold an open file handle (simulating Excel locking the file on Windows)
    locker = subprocess.Popen(
        [sys.executable, "-c", "import sys, time; f=open(sys.argv[1],'rb'); time.sleep(5)", str(locked_file)]
    )

    try:
        stdout, stderr = proc.communicate(timeout=20)
        assert proc.returncode == 0, stderr
        assert "DEFERRED_REAPER_ARMED" in stdout
        # Payload is already burned even though temp file was locked
        assert not (burner_dir / "payload").exists()
    finally:
        locker.wait(timeout=10)

    # Once locker closes (like closing Excel), deferred reaper deletes temp_dir
    reaper_deadline = time.time() + 5
    while time.time() < reaper_deadline:
        if not temp_dir.exists():
            break
        time.sleep(0.2)

    assert not temp_dir.exists(), "Deferred reaper failed to delete temp_dir after file lock released"


