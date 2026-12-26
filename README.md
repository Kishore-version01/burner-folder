# Burner Folder 📁🔥

> **An Experimental Self-Expiring File Container (Project BurntWood)**  
> A local-first experimental application exploring ephemeral file distribution, time-bound access, AES-256-GCM encrypted payloads, crash recovery, and automated filesystem cleanup with zero server infrastructure.

[![CI](https://github.com/Kishore-version01/burner-folder/actions/workflows/ci.yml/badge.svg)](https://github.com/Kishore-version01/burner-folder/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Cryptography](https://img.shields.io/badge/Cryptography-AES--256--GCM%20%7C%20PBKDF2-orange)](#cryptographic--security-design)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-brightgreen)](#prerequisites--installation)
[![Architecture](https://img.shields.io/badge/Architecture-100%25%20Local%20%2F%20Zero--Server-blue)](#how-it-works-lifecycle)

---

## Table of Contents

- [Overview](#overview)
- [Research Experiment & Limitations](#research-experiment--limitations)
- [Key Features](#key-features)
- [How It Works (Lifecycle)](#how-it-works-lifecycle)
- [Project Structure](#project-structure)
- [Prerequisites & Installation](#prerequisites--installation)
- [Quick Start Guide](#quick-start-guide)
  - [1. Creating a Burner Folder](#1-creating-a-burner-folder)
  - [2. Launching and Viewing Files](#2-launching-and-viewing-files)
- [Command-Line Options](#command-line-options)
- [How to Share & Distribute (.zip)](#how-to-share--distribute-zip)
- [Self-Destruction Mechanics](#self-destruction-mechanics)
- [Cryptographic & Security Design](#cryptographic--security-design)
- [Troubleshooting & FAQ](#troubleshooting--faq)
- [Contributing & Security](#contributing--security)
- [License](#license)

---

## Overview

Traditional file encryption tools require recipients to store and manage private keys, while cloud "burn-after-reading" services rely on centralized remote servers to hold and wipe files.

**Burner Folder** explores an alternative local-first design:
- Files are encrypted into authenticated ciphertext packages (`.enc`).
- The launcher decrypts files on-demand into an isolated, ephemeral OS temporary directory and immediately opens the native File Explorer.
- A live console timer counts down the access window.
- Upon timer expiry (or user abort), **the temporary directory is purged**, **the encrypted payload files are deleted**, and **the cryptographic key material in `launcher.py` is overwritten**.
- The folder itself remains on disk with a tombstone expiration notice, preventing Windows process-locking errors while removing key material and ciphertext from disk.

---

## Research Experiment & Limitations

> [!WARNING]
> **This software is an experimental proof-of-concept (PoC), not a hardened DRM or military-grade secure deletion tool.**  
> It was developed to explore whether time-bound file access can function **entirely locally without a central server**.

### Responsible Use & Legal Notice

> [!CAUTION]
> **Authorized, Lawful, and Educational Use Only.**  
> This tool is provided solely for research, education, and legitimate ephemeral sharing of files you own or are explicitly authorized to distribute and destroy.
>
> **Do not use this software for malicious or unlawful purposes**, including:
> - Encrypting, locking, or deleting someone else's data without explicit authorization (e.g., ransomware-like behavior or extortion).
> - Concealing contraband, evading lawful oversight, or obstructing investigations / destroying evidence subject to legal retention.
> - Packaging, distributing, or concealing malware inside generated `launcher.py` scripts.
>
> **Recipients:** Only run `launcher.py` from sources you trust—it executes Python code locally and deletes files inside its own folder and temporary directory.
>
> *This notice expresses project intent and does not modify the [MIT License](LICENSE). Users are solely responsible for complying with all applicable laws and regulations. The authors and contributors assume no liability for misuse.*

### Fundamental Technical Limitations:

1. **The Local DRM Paradox (Analog Hole & Memory)**:
   - Once a file is decrypted and displayed on screen, the recipient can take screenshots, photograph the screen, or copy/paste content. Preventing a user from copying data displayed on hardware they physically control is fundamentally impossible without proprietary OS-level hardware DRM (e.g. Widevine/FairPlay).

2. **Embedded Key vs. Passphrase Mode**:
   - In default **Embedded Key Mode**, `launcher.py` stores the AES-256 key in plain text for zero-prompt convenience—a recipient can inspect `launcher.py` before running it. Use `--password` (`PBKDF2-HMAC-SHA256`) whenever you want **zero-key-on-disk** protection.

3. **Copy-on-View During the Active Window**:
   - While the temporary folder is open in File Explorer during the countdown, a recipient can copy or drag-and-drop the files to another location on their drive before the timer reaches zero.

4. **Forensic Recovery vs. Standard File Deletion**:
   - The cleanup routines utilize standard operating system deletion calls (`shutil.rmtree` / `unlink`). On unencrypted drives (especially older HDDs), forensic data recovery software could potentially recover file fragments from unallocated space. It does not perform multi-pass cryptographic data wiping (e.g., DoD 5220.22-M).

5. **Abrupt Process Termination / Power Loss**:
   - `Ctrl+C` and `SIGTERM` trigger immediate cleanup, and a detached watchdog handles `SIGKILL` / terminal-close events. However, if power is lost—or if both `launcher.py` and its watchdog are terminated via Task Manager's *End process tree*—decrypted files remain in `%TEMP%` until `launcher.py` is run again (when validated `session.json` recovery purges them).

6. **Memory Zeroization**:
   - Clearing key references (`key = b""`) does not securely wipe Python's immutable `bytes` objects from RAM; the OS may also have paged them. File-level destruction (overwriting `launcher.py` and deleting ciphertext/temp files) is the enforceable guarantee, not RAM erasure.

7. **Empty Directories**:
   - Only files are encrypted and packaged. Empty source directories are not preserved when the Burner folder is created.

### What This Experiment Actually Achieves:
- **Zero-Server Ephemeral Sharing**: Proves a zero-infrastructure workflow for sharing sensitive packages that automatically clean up after themselves.
- **Protection Against Forgotten / Leaked Files**: Prevents sensitive files from lingering forgotten on a recipient's desktop or downloads folder indefinitely.
- **Cold-Storage Security**: Files in transit and sitting on disk remain strong AES-256-GCM ciphertext until explicitly launched.

---

## Key Features

- 🔐 **AES-256-GCM + Optional Passphrase Mode (`--password`)**: Derives the encryption key at runtime via `PBKDF2-HMAC-SHA256` (600,000 iterations) so no key ever touches disk.
- 📂 **Recursive Directory Packaging**: Preserves nested folder structures inside `payload/` with path-traversal protection on extraction.
- 🔄 **Crash & Interruption Recovery**: Tracks non-sensitive wall-clock state in `session.json` so force-killed sessions purge orphaned temp files and enforce expiration on the next launch.
- 📋 **Burn Audit Report**: Outputs a structured lifecycle summary (Session ID, timestamps, file/directory counts, cleanup status) without logging sensitive contents.
- ⏱️ **Configurable Ephemeral Window**: Set any access timer (e.g., 30s, 60s, 300s) with a live, in-terminal countdown.
- 🧹 **Two-Tier Self-Destruction**:
  - Ephemeral decrypted files wiped from `%TEMP%` / `/tmp` (with retry/read-only handling for Windows locks).
  - Encrypted payload files wiped from disk; key material permanently overwritten in `launcher.py`.
- 📦 **One-Command Sharing (`--zip`)**: Optionally bundle the generated Burner folder into a `.zip` archive.
- 📁 **Folder Preservation & Tombstone State**: Does not delete the root directory itself, preventing OS file-locking crashes (`WinError 32`), and leaves an informative tombstone on re-run.
- 🖥️ **Cross-Platform OS Integration**: Automatically opens Windows File Explorer, macOS Finder, or Linux file managers (`xdg-open`).

---

## How It Works (Lifecycle)

```mermaid
flowchart TD
    A["Source Folder (Untouched)"] -->|create_burner.py| B["Burner Package Created"]
    B --> C["Burner_<name>/\n├── launcher.py (Key/Salt & Timer)\n└── payload/*.enc (AES-256-GCM Ciphertext)"]
    C -->|Share as .zip / Direct Run| D["Recipient runs python launcher.py"]
    D --> E["Decrypts into %TEMP%/burner_access_..."]
    E --> F["Opens Native OS File Explorer"]
    F --> G["Live Console Countdown (e.g. 60s)"]
    G -->|Timer reaches 0 OR Ctrl+C| H["Self-Destruction Sequence Initiated"]
    H --> I["Wipe Ephemeral Files in %TEMP%"]
    H --> J["Delete payload/ Ciphertext Files"]
    H --> K["Eradicate Key & Overwrite launcher.py with Tombstone"]
    I --> L["Permanent Inaccessibility Achieved"]
    J --> L
    K --> L
```

---

## Project Structure

```text
Project BurntWood/
├── .github/
│   ├── ISSUE_TEMPLATE/         # Bug report & feature request forms
│   ├── workflows/ci.yml        # Cross-platform pytest, ruff & pylint CI
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── dependabot.yml          # Automated dependency updates
├── create_burner.py            # Interactive CLI wizard & AES-256-GCM packager
├── launcher_template.py        # Template for generated launchers (watchdog + reaper)
├── docs/
│   ├── testing-guide.md        # Step-by-step manual verification walkthrough
│   └── threat-model.md         # Asset analysis & failure-mode documentation
├── tests/
│   └── test_burner_lifecycle.py # Automated pytest lifecycle suite
├── test_source_files/          # Sample source files for testing
│   ├── credentials.json
│   ├── mission.csv
│   └── secret_notes.txt
├── requirements.txt            # Runtime dependency (cryptography)
├── requirements-dev.txt        # Test & lint tooling (pytest, ruff, pylint)
├── pyproject.toml              # Project metadata, Ruff & pytest configuration
├── .pylintrc                   # Pylint configuration
├── .editorconfig               # Consistent editor formatting rules
├── .gitattributes              # Line-ending normalization
├── .gitignore                  # Ignores generated Burner packages/archives
├── CONTRIBUTING.md             # Contribution guidelines
├── CODE_OF_CONDUCT.md          # Contributor Covenant v2.1
├── SECURITY.md                 # Vulnerability reporting policy
├── CHANGELOG.md                # Release history
├── LICENSE                     # MIT License
└── README.md                   # Project documentation
```

---

## Prerequisites & Installation

### Requirements
- **Python**: Version 3.10 or higher.
- **Dependencies**: `cryptography` package (install via `pip install -r requirements.txt`).

### Installation

Clone or download this repository, then install the required dependency:

```powershell
pip install -r requirements.txt
```

For development (tests and linting):

```powershell
pip install -r requirements-dev.txt
```

*(On macOS/Linux, use `pip3` if `pip` is not mapped to Python 3.)**

---

## Quick Start Guide

### 1. Creating a Burner Folder

Launch the interactive creation wizard:

```powershell
python create_burner.py
```

The wizard will guide you through six prompts (or use [CLI flags](#command-line-options)):

```text
=================================================================
 BURNER FOLDER CREATION WIZARD
=================================================================
This wizard will package any folder into a self-destructing Burner folder.
Original files will remain untouched.

Enter path to source folder to burn: test_source_files
-> Found 3 file(s) in source directory (including subdirectories).

Enter destination path for Burner folder [default: Burner_test_source_files]: [Press Enter]
Enter countdown timer in seconds [default: 60]: 30
Protect with a passphrase (key never stored on disk)? (y/n) [default: n]: y
Enter passphrase to lock Burner folder: ********
Confirm passphrase: ********
Permanently burn payload files & key after viewing? (y/n) [default: y]: [Press Enter]
Also create a .zip archive for sharing? (y/n) [default: n]: [Press Enter]

=================================================================
 CREATING BURNER FOLDER PACKAGE (AES-256-GCM)
=================================================================
Source Folder     : ...\test_source_files
Destination Folder: ...\Burner_test_source_files
Countdown Window  : 30 seconds
Encryption Mode   : PBKDF2-HMAC-SHA256 + AES-256-GCM (Zero-key-on-disk)
Self-Destruct Mode: PERMANENT BURN (Wipes files & keys)
=================================================================

[1/3] Encrypting 3 file(s) into payload/...
  [OK] Encrypted: credentials.json -> payload/credentials.json.enc
  [OK] Encrypted: mission.csv -> payload/mission.csv.enc
  [OK] Encrypted: secret_notes.txt -> payload/secret_notes.txt.enc

[2/3] Generating launcher.py from template...
  [OK] Created: launcher.py

[3/3] Finalizing...
#################################################################
 [SUCCESS] BURNER FOLDER CREATED SUCCESSFULLY!
#################################################################
```

> **Note:** Your original source files in `test_source_files` remain completely untouched and unaltered.

---

### 2. Launching and Viewing Files

Navigate to the generated Burner folder and run the launcher:

```powershell
cd Burner_test_source_files
python launcher.py
```

**What you will see:**
1. A fresh directory is generated in your OS temporary area (e.g. `C:\Users\<user>\AppData\Local\Temp\burner_access_...`).
2. Your native File Explorer will pop up showing the readable, decrypted files.
3. Your terminal displays a live countdown:
   ```text
   ==> Time remaining:  28s [Files active in temp folder]
   ```
4. When the countdown reaches `0` (or if you press `Ctrl+C`):
   - The temporary decrypted files are purged (or armed for deferred cleanup if locked by another app).
   - The `payload/` directory and `session.json` are wiped.
   - The cryptographic material in `launcher.py` is overwritten with an audit tombstone.
   - A structured **BURNER REPORT** is printed.

If anyone attempts to run `python launcher.py` a second time:

```text
=================================================================
 BURNER FOLDER - STATUS: EXPIRED & DESTROYED
=================================================================
This Burner Folder has already self-destructed.
All payload files and cryptographic material were destroyed.
Session ID     : 439225A2
Expired At     : 2026-11-29 17:40:17 UTC
Cleanup Status : SUCCESS
Payload Status : WIPED
=================================================================
```

> **Want to test all edge cases?** See the step-by-step [Manual Testing Guide](docs/testing-guide.md) (Safe Mode, Passphrase Mode, `SIGKILL` Watchdog, `session.json` recovery, and Locked-File Deferred Reaper).

---

## Command-Line Options

For automated workflows, scripts, or advanced users, `create_burner.py` supports CLI flags:

| Flag | Short | Type | Default | Description |
|---|---|---|---|---|
| `--source` | `-s` | `string` | *None* | Path to the folder containing source files to package (recursive). |
| `--output` | `-o` | `string` | `source_path.parent / Burner_<name>` | Output directory path for the generated Burner folder. |
| `--timer` | `-t` | `int` | `60` | Number of seconds files remain accessible. |
| `--password` | `-p` | `flag` | `False` | Protect with a passphrase (`PBKDF2-HMAC-SHA256`, zero-key-on-disk). |
| `--zip` | `-z` | `flag` | `False` | Also generate a distributable `.zip` archive. |
| `--safe` | | `flag` | `False` | **Safe Mode**: Leaves the encrypted payload intact for repeated testing. |
| `--force` | | `flag` | `False` | Overwrite an existing non-empty output folder (wipes its contents and regenerates the package). |

### Output & Overwrite Rules
- The output path must not equal the source folder, live inside it, or contain it.
- An existing **empty** output folder is reused; an existing **non-empty** folder is refused unless `--force` is passed (the wizard asks for confirmation and wipes it on approval).
- An existing file at the output path is rejected with an error.
- Only regular files are encrypted; empty source directories are not preserved.

### Environment Variables
- `BURNER_PASSWORD`: Supplies the passphrase non-interactively for both `create_burner.py --password` and the generated launcher (an empty value is treated as unset). Note that environment variables can be visible to other processes and may be captured in shell history/CI logs.
- `BURNER_NO_EXPLORER`: Set to `1` to skip opening the OS file manager when the launcher decrypts files (useful for automated tests and headless environments).

### Examples

**Passphrase-protected 45-second Burner folder with `.zip` export:**
```powershell
python create_burner.py --source ./test_source_files --output ./Burner_Confidential --timer 45 --password --zip
```

**Safe Mode (keep encrypted payload for repeated testing):**
```powershell
python create_burner.py --source ./test_source_files --output ./Burner_Test --timer 15 --safe
```

### Running Automated Tests & Linters
```powershell
pip install -r requirements-dev.txt
python -m pytest -v
ruff check .
ruff format --check .
pylint create_burner.py launcher_template.py tests/test_burner_lifecycle.py
```

> Note: The locked-file deferred-reaper tests rely on Windows mandatory file locking and are skipped on macOS/Linux; all other tests run cross-platform. Run the suite from a normal local drive (some cloud-synced folders and sandboxed filesystems can prevent the OS temp-dir locking assertions from behaving as expected).

---

## How to Share & Distribute (.zip)

To share a Burner folder with a recipient:

### 1. Compress the Folder to `.zip`
- **Windows GUI**: Right-click the generated burner folder (e.g., `Burner_test_source_files`) → **Compress to ZIP file**.
- **PowerShell**:
  ```powershell
  Compress-Archive -Path .\Burner_test_source_files -DestinationPath .\Burner_test_source_files.zip
  ```
- **macOS / Linux**:
  ```bash
  zip -r Burner_test_source_files.zip Burner_test_source_files/
  ```

### 2. Instructions for the Recipient
Share the `.zip` along with these instructions:
1. Extract `Burner_test_source_files.zip`.
2. Ensure Python 3 and `cryptography` are installed:
   ```bash
   pip install cryptography
   ```
3. Open a terminal inside the extracted folder and run:
   ```bash
   python launcher.py
   ```

---

## Self-Destruction Mechanics

| Lifecycle State | Ephemeral Files (`%TEMP%`) | Encrypted Payload (`payload/`) | Script (`launcher.py`) | Root Folder |
|---|---|---|---|---|
| **Before Run** | Does not exist | Present (`*.enc` ciphertext) | Contains Key & Timer | Present |
| **During Countdown** | Decrypted & Accessible | Present | Active execution | Present |
| **After Countdown** | **Purged** (`rmtree`; reaper armed if locked) | **Purged** (`rmtree`; reaper armed if locked) | **Key overwritten; Tombstone written** | **Preserved** |
| **Subsequent Runs** | Does not exist | Does not exist | Prints "Expired & Destroyed" (with Payload Status) | Preserved |

---

## Cryptographic & Security Design

- **Cipher**: **AES-256-GCM** (`cryptography.hazmat.primitives.ciphers.aead.AESGCM`) with a fresh 12-byte random nonce per file for authenticated encryption (confidentiality + integrity).
- **Key Management**:
  - **Passphrase Mode (`--password`)**: Derives the 256-bit key at runtime using `PBKDF2-HMAC-SHA256` (600,000 iterations, 16-byte random salt). No key or password is ever stored on disk.
  - **Embedded Mode (default)**: Generates a random 256-bit key stored in `launcher.py` and overwritten with a tombstone upon expiration.
- **Crash, `SIGKILL`, & Locked-File Recovery**:
  - Active sessions write non-sensitive wall-clock metadata (`session_id`, timestamps, counts, `temp_dir`) to `session.json` and spawn a detached **watchdog process** that purges `%TEMP%` and burns `payload/` if `launcher.py` is force-killed (`kill -9` / Task Manager), or if the launcher hangs past its expiration (10-second grace period).
  - On recovery, `session.json` is schema-validated: `temp_dir` is only deleted if it resolves to a direct `burner_access_*` child of the OS temp directory, so a tampered session file cannot delete arbitrary folders. Unparseable/invalid state is ignored; malformed `ACTIVE` state fails closed and is treated as expired.
  - If an external application (e.g., Excel) holds an exclusive Windows file lock (`WinError 32`) past the countdown, a detached **deferred reaper** retries (with read-only handling) once per second for up to 1 hour, deleting the remaining temp folder and/or locked payload files as soon as the handle closes.
  - If power is lost, `session.json` triggers cleanup on the next launch.
  - If a payload file fails authentication/decryption after launch, the launcher aborts with an error, leaves `payload/` and `launcher.py` intact (so intact data is never destroyed by a damaged file), and only removes the temporary files and `session.json`.
- **Threat Model**: See [docs/threat-model.md](docs/threat-model.md) for full asset analysis, adversary scenarios, and *"What happens when things go wrong?"* documentation.

---

## Troubleshooting & FAQ

#### Q: Getting `SyntaxError: unterminated string literal` on line 138?
This was resolved in the latest release by transitioning to [`launcher_template.py`](launcher_template.py). If you encounter this in an older generated folder, simply recreate it using `python create_burner.py`.

#### Q: Getting `ModuleNotFoundError: No module named 'cryptography'`?
Install the required cryptography library:
```powershell
pip install cryptography
```

#### Q: What happens if I close the terminal early with `Ctrl+C`?
The script intercepts `KeyboardInterrupt` and immediately triggers the self-destruction sequence, ensuring no decrypted files are left behind in the OS temporary directory.

#### Q: What happens if a file is open in Excel (or another app) when the timer expires?
On Windows, apps like Excel hold an exclusive file lock (`WinError 32`), preventing immediate deletion while open. `launcher.py` immediately burns the encryption key (overwrites `launcher.py` with a tombstone), attempts to delete `payload/`, prints `Cleanup status : PARTIAL (DEFERRED_REAPER_ARMED)`, and spawns a detached background reaper that deletes the remaining `%TEMP%` files automatically as soon as you close the app. If a payload file itself is locked, the report shows `Payload status : PARTIAL (REAPER_ARMED)` and the reaper removes those files too once released.

#### Q: Why didn't the Burner folder delete itself entirely?
Operating systems (especially Windows) hold open file locks on the currently executing script and the current working directory. Deleting the parent directory while inside it causes OS access errors (`WinError 32`). Leaving the folder preserved with an empty payload and a tombstone notice ensures 100% clean, error-free execution while guaranteeing total data destruction.

---

## Contributing & Security

- Contributions are welcome! Read [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, checks, and PR guidelines.
- Participation is governed by our [Code of Conduct](CODE_OF_CONDUCT.md).
- To report a security vulnerability privately, see [SECURITY.md](SECURITY.md) (please do not open a public issue).
- Release history is tracked in [CHANGELOG.md](CHANGELOG.md).

---

## License

Prototype released for research and educational purposes under the [MIT License](LICENSE).
