"""End-to-end lifecycle tests for Burner folder creation and self-destruction."""

# pylint: disable=redefined-outer-name, missing-function-docstring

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


def run_cmd(
    args: list[str], cwd: Path, env_overrides: dict | None = None
) -> subprocess.CompletedProcess:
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
        check=False,
    )


def temp_env(isolated_temp: Path, **overrides: str) -> dict[str, str]:
    env = {
        "TMP": str(isolated_temp),
        "TEMP": str(isolated_temp),
        "TMPDIR": str(isolated_temp),
    }
    env.update(overrides)
    return env


def make_burner(
    sample_source: Path,
    burner_dir: Path,
    *extra_args: str,
    env_overrides: dict | None = None,
) -> subprocess.CompletedProcess:
    return run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), *extra_args],
        cwd=ROOT_DIR,
        env_overrides=env_overrides,
    )


@pytest.fixture
def sample_source(tmp_path: Path) -> Path:
    src = tmp_path / "source_docs"
    (src / "nested" / "deep").mkdir(parents=True)
    (src / "root_secret.txt").write_text("top-level secret", encoding="utf-8")
    (src / "nested" / "config.json").write_text('{"token": "abc123"}', encoding="utf-8")
    (src / "nested" / "deep" / "binary.bin").write_bytes(b"\x00\x01\x02\xff\xfe")
    return src


@pytest.fixture
def isolated_temp(tmp_path: Path) -> Path:
    temp_root = tmp_path / "os_temp"
    temp_root.mkdir()
    return temp_root


def write_past_session(session_file: Path, temp_dir: Path, session_id: str = "DEAD1234") -> None:
    past_expiry = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
    state = {
        "session_id": session_id,
        "status": "ACTIVE",
        "created_at": "2026-01-01 00:00:00 UTC",
        "activated_at": "2026-01-01 00:00:00 UTC",
        "expires_at": past_expiry,
        "temp_dir": str(temp_dir),
        "files_processed": 3,
        "directories_processed": 2,
    }
    session_file.write_text(json.dumps(state), encoding="utf-8")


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
        [
            str(CREATE_BURNER),
            "-s",
            str(sample_source),
            "-o",
            str(burner_dir),
            "-t",
            "1",
            "--password",
        ],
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


def test_crash_recovery_purges_orphaned_temp_and_burns(
    sample_source: Path, tmp_path: Path, isolated_temp: Path
):
    burner_dir = tmp_path / "Burner_Crash"
    res = make_burner(sample_source, burner_dir, "-t", "10")
    assert res.returncode == 0, res.stderr

    # Simulate an abrupt kill mid-session with leftover orphaned temp files
    orphaned_temp = isolated_temp / "burner_access_orphaned"
    orphaned_temp.mkdir()
    (orphaned_temp / "leaked.txt").write_text("leftover", encoding="utf-8")
    write_past_session(burner_dir / "session.json", orphaned_temp)

    recovery_run = run_cmd(
        [str(burner_dir / "launcher.py")],
        cwd=burner_dir,
        env_overrides=temp_env(isolated_temp),
    )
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
    proc = subprocess.Popen(  # pylint: disable=consider-using-with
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
            except (OSError, ValueError):
                pass
        time.sleep(0.1)

    assert temp_dir is not None and temp_dir.exists(), "Temp dir was not created in time"

    # Abruptly force-kill launcher.py (finally block cannot execute)
    proc.kill()
    proc.wait(timeout=5)

    # Detached watchdog should detect dead parent and purge temp + burn payload
    watchdog_deadline = time.time() + 6
    while time.time() < watchdog_deadline:
        if (
            not temp_dir.exists()
            and not (burner_dir / "payload").exists()
            and not session_file.exists()
        ):
            break
        time.sleep(0.2)

    assert not temp_dir.exists(), "Watchdog failed to purge orphaned temp_dir after SIGKILL"
    assert not (burner_dir / "payload").exists(), "Watchdog failed to wipe payload after SIGKILL"
    assert not session_file.exists()
    assert "WATCHDOG_BURNED" in (burner_dir / "launcher.py").read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="Relies on Windows mandatory file locking")
def test_locked_file_deferred_reaper_cleans_up_after_app_closes(
    sample_source: Path, tmp_path: Path
):
    burner_dir = tmp_path / "Burner_Locked"
    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(sample_source), "-o", str(burner_dir), "-t", "2"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 0, res.stderr

    env = os.environ.copy()
    env["BURNER_NO_EXPLORER"] = "1"
    proc = subprocess.Popen(  # pylint: disable=consider-using-with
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
            except (OSError, ValueError):
                pass
        time.sleep(0.1)

    assert locked_file is not None and locked_file.exists()

    # Hold an open file handle (simulating Excel locking the file on Windows)
    locker = subprocess.Popen(  # pylint: disable=consider-using-with
        [
            sys.executable,
            "-c",
            "import sys, time; f=open(sys.argv[1],'rb'); time.sleep(5)",
            str(locked_file),
        ]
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

    assert not temp_dir.exists(), (
        "Deferred reaper failed to delete temp_dir after file lock released"
    )


def test_recovery_ignores_unsafe_temp_dir(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Evil"
    assert make_burner(sample_source, burner_dir, "-t", "10").returncode == 0
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "important.txt").write_text("keep me", encoding="utf-8")
    write_past_session(burner_dir / "session.json", victim, session_id="EVIL0001")

    run = run_cmd([str(burner_dir / "launcher.py")], cwd=burner_dir)
    assert run.returncode == 0, run.stderr
    assert "Ignoring unsafe temp_dir" in run.stdout
    assert "RECOVERY_BURNED" in run.stdout
    assert victim.exists()
    assert (victim / "important.txt").exists()
    assert not (burner_dir / "payload").exists()


@pytest.mark.parametrize(
    "state",
    [
        {"status": "ACTIVE", "expires_at": "not-a-date", "session_id": "BAD00001"},
        {"status": "ACTIVE", "session_id": "BAD00002"},
        {"status": "ACTIVE", "expires_at": 123, "session_id": "BAD00003"},
    ],
)
def test_malformed_active_session_fails_closed(sample_source: Path, tmp_path: Path, state: dict):
    burner_dir = tmp_path / "Burner_CorruptState"
    assert make_burner(sample_source, burner_dir, "-t", "30").returncode == 0
    (burner_dir / "session.json").write_text(json.dumps(state), encoding="utf-8")

    run = run_cmd([str(burner_dir / "launcher.py")], cwd=burner_dir)
    assert run.returncode == 0, run.stderr
    assert "Traceback" not in run.stderr
    assert "malformed" in run.stdout
    assert "RECOVERY_BURNED" in run.stdout
    assert not (burner_dir / "payload").exists()


@pytest.mark.parametrize("raw_session", ["not-json", "[]", "null"])
def test_invalid_or_non_dict_session_is_ignored(
    sample_source: Path, tmp_path: Path, isolated_temp: Path, raw_session: str
):
    burner_dir = tmp_path / "Burner_BadJson"
    assert make_burner(sample_source, burner_dir, "-t", "1", "--safe").returncode == 0
    (burner_dir / "session.json").write_text(raw_session, encoding="utf-8")

    run = run_cmd(
        [str(burner_dir / "launcher.py")],
        cwd=burner_dir,
        env_overrides=temp_env(isolated_temp),
    )
    assert run.returncode == 0, run.stderr
    assert "Traceback" not in run.stderr
    assert "Cleanup status        : SUCCESS" in run.stdout
    assert (burner_dir / "payload").exists()
    assert not (burner_dir / "session.json").exists()


def test_corrupt_later_payload_preserves_payload_and_launcher(
    sample_source: Path, tmp_path: Path, isolated_temp: Path
):
    burner_dir = tmp_path / "Burner_CorruptPayload"
    password = "correct-horse-battery-staple"
    res = make_burner(
        sample_source,
        burner_dir,
        "-t",
        "1",
        "--password",
        env_overrides={"BURNER_PASSWORD": password},
    )
    assert res.returncode == 0, res.stderr

    enc_files = sorted((burner_dir / "payload").rglob("*.enc"))
    assert len(enc_files) == 3
    blob = bytearray(enc_files[1].read_bytes())
    blob[-1] ^= 0xFF
    enc_files[1].write_bytes(bytes(blob))
    launcher_before = (burner_dir / "launcher.py").read_text(encoding="utf-8")

    run = run_cmd(
        [str(burner_dir / "launcher.py")],
        cwd=burner_dir,
        env_overrides=temp_env(isolated_temp, BURNER_PASSWORD=password),
    )
    assert run.returncode != 0
    assert "Payload processing failed" in run.stdout
    assert "Cleanup status        : FAILED (DECRYPTION)" in run.stdout
    assert len(list((burner_dir / "payload").rglob("*.enc"))) == 3
    assert (burner_dir / "launcher.py").read_text(encoding="utf-8") == launcher_before
    assert not (burner_dir / "session.json").exists()
    assert not list(isolated_temp.iterdir())


@pytest.mark.parametrize("case", ["same", "output_inside_source", "source_inside_output"])
def test_overlapping_source_and_output_are_rejected(sample_source: Path, tmp_path: Path, case: str):
    if case == "same":
        source, output = sample_source, sample_source
    elif case == "output_inside_source":
        source, output = sample_source, sample_source / "Burner_Nested"
    else:
        output = tmp_path / "parent_out"
        source = output / "source_docs"
        source.mkdir(parents=True)
        (source / "root_secret.txt").write_text("x", encoding="utf-8")

    res = run_cmd(
        [str(CREATE_BURNER), "-s", str(source), "-o", str(output), "-t", "5"],
        cwd=ROOT_DIR,
    )
    assert res.returncode == 1
    assert "[ERROR]" in res.stdout
    assert "Traceback" not in res.stderr
    if case == "same":
        assert not (source / "payload").exists()
        assert not (source / "launcher.py").exists()
    elif case == "output_inside_source":
        assert not output.exists()
    else:
        assert (source / "root_secret.txt").exists()
        assert not (output / "payload").exists()


def test_existing_output_file_is_rejected(sample_source: Path, tmp_path: Path):
    output_file = tmp_path / "existing_file.txt"
    output_file.write_text("keep", encoding="utf-8")

    res = make_burner(sample_source, output_file, "-t", "5")
    assert res.returncode == 1
    assert "not a directory" in res.stdout
    assert "Traceback" not in res.stderr
    assert output_file.read_text(encoding="utf-8") == "keep"


def test_existing_nonempty_output_requires_force(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Existing"
    assert make_burner(sample_source, burner_dir, "-t", "5").returncode == 0
    stale = burner_dir / "stale.txt"
    stale.write_text("stale", encoding="utf-8")

    blocked = make_burner(sample_source, burner_dir, "-t", "5")
    assert blocked.returncode == 1
    assert "already exists" in blocked.stdout
    assert stale.exists()

    forced = make_burner(sample_source, burner_dir, "-t", "5", "--force", "--zip")
    assert forced.returncode == 0, forced.stderr
    assert not stale.exists()
    assert (burner_dir / "payload" / "root_secret.txt.enc").exists()
    zip_path = tmp_path / "Burner_Existing.zip"
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
    assert not any(name.endswith("stale.txt") for name in names)
    assert "Burner_Existing/payload/root_secret.txt.enc" in names


def test_existing_empty_output_directory_is_allowed(sample_source: Path, tmp_path: Path):
    burner_dir = tmp_path / "Burner_Empty"
    burner_dir.mkdir()

    res = make_burner(sample_source, burner_dir, "-t", "5")
    assert res.returncode == 0, res.stderr
    assert (burner_dir / "launcher.py").exists()


def test_normal_expiry_writes_full_launcher_tombstone(
    sample_source: Path, tmp_path: Path, isolated_temp: Path
):
    burner_dir = tmp_path / "Burner_FullTombstone"
    assert make_burner(sample_source, burner_dir, "-t", "1").returncode == 0

    run = run_cmd(
        [str(burner_dir / "launcher.py")],
        cwd=burner_dir,
        env_overrides=temp_env(isolated_temp),
    )
    assert run.returncode == 0, run.stderr
    tombstone = (burner_dir / "launcher.py").read_text(encoding="utf-8")
    assert "WATCHDOG_BURNED" not in tombstone
    assert "files_processed" in tombstone
    assert "payload_status" in tombstone
    assert "WIPED" in tombstone
    assert not (burner_dir / "payload").exists()

    second = run_cmd([str(burner_dir / "launcher.py")], cwd=burner_dir)
    assert second.returncode == 0
    assert "Payload Status : WIPED" in second.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="Relies on Windows mandatory file locking")
def test_expired_recovery_arms_reaper_for_locked_orphan_temp(
    sample_source: Path, tmp_path: Path, isolated_temp: Path
):
    burner_dir = tmp_path / "Burner_LockedRecovery"
    assert make_burner(sample_source, burner_dir, "-t", "10").returncode == 0
    orphan = isolated_temp / "burner_access_locked"
    orphan.mkdir()
    locked_file = orphan / "leaked.txt"
    locked_file.write_text("leftover", encoding="utf-8")
    write_past_session(burner_dir / "session.json", orphan)

    with open(locked_file, "rb"):
        run = run_cmd(
            [str(burner_dir / "launcher.py")],
            cwd=burner_dir,
            env_overrides=temp_env(isolated_temp),
        )
        assert run.returncode == 0, run.stderr
        assert "DEFERRED_REAPER_ARMED" in run.stdout
        assert not (burner_dir / "payload").exists()

    deadline = time.time() + 15
    while time.time() < deadline and orphan.exists():
        time.sleep(0.2)
    assert not orphan.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Relies on Windows mandatory file locking")
def test_locked_payload_reports_partial_and_reaper_cleans_up(
    sample_source: Path, tmp_path: Path, isolated_temp: Path
):
    burner_dir = tmp_path / "Burner_LockedPayload"
    assert make_burner(sample_source, burner_dir, "-t", "1").returncode == 0
    target = burner_dir / "payload" / "root_secret.txt.enc"

    with open(target, "rb"):
        run = run_cmd(
            [str(burner_dir / "launcher.py")],
            cwd=burner_dir,
            env_overrides=temp_env(isolated_temp),
        )
        assert run.returncode == 0, run.stderr
        assert "Payload status        : PARTIAL" in run.stdout
        assert "[OK] Payload, session state, and cache wiped." not in run.stdout
        assert (burner_dir / "payload").exists()
        assert "AESGCM" not in (burner_dir / "launcher.py").read_text(encoding="utf-8")

    deadline = time.time() + 15
    while time.time() < deadline and (burner_dir / "payload").exists():
        time.sleep(0.2)
    assert not (burner_dir / "payload").exists()
