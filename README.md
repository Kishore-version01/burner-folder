# Burner Folder 📁🔥

> **An Experimental Self-Expiring File Container (Project BurntWood)**  
> A local-first experimental application exploring ephemeral file distribution, time-bound access, AES-256-GCM encrypted payloads, crash recovery, and automated filesystem cleanup with zero server infrastructure.

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Cryptography](https://img.shields.io/badge/Cryptography-AES--256--GCM%20%7C%20PBKDF2-orange)](#cryptographic-design)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-brightgreen)](#cross-platform-support)
[![Architecture](https://img.shields.io/badge/Architecture-100%25%20Local%20%2F%20Zero--Server-blue)](#operational-lifecycle)

---

## Table of Contents

- [Overview](#overview)
- [⚠️ Research Experiment & Limitations](#️-research-experiment--limitations)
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

---

## Overview

Traditional file encryption tools require recipients to store and manage private keys, while cloud "burn-after-reading" services rely on centralized remote servers to hold and wipe files.

**Burner Folder** explores an alternative local-first design:
- Files are encrypted into authenticated ciphertext packages (`.enc`).
- The launcher decrypts files on-demand into an isolated, ephemeral OS temporary directory and immediately opens the native File Explorer.
- A live console timer counts down the access window.
- Upon timer expiry (or user abort), **the temporary directory is purged**, **the encrypted payload files are deleted**, and **the cryptographic key is permanently erased**.
- The folder itself remains on disk with an immutable expiration notice, preventing Windows process-locking errors while guaranteeing all underlying data is irreversibly destroyed.

---

## ⚠️ Research Experiment & Limitations

> [!WARNING]
> **This software is an experimental proof-of-concept (PoC), not a hardened DRM or military-grade secure deletion tool.**  
> It was developed to explore whether time-bound file access can function **entirely locally without a central server**.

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
   - `Ctrl+C` and `SIGTERM` trigger immediate cleanup, and a detached watchdog handles `SIGKILL` / terminal-close events. However, if power is lost—or if both `launcher.py` and its watchdog are terminated via Task Manager's *End process tree*—decrypted files remain in `%TEMP%` until `launcher.py` is run again (when `session.json` recovery purges them).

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
├── requirements.txt            # Python dependencies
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
pip install cryptography
```

*(On macOS/Linux, use `pip3 install cryptography`)*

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
=================================================================
```

> **Want to test all edge cases?** See the step-by-step [Manual Testing Guide](docs/testing-guide.md) (Safe Mode, Passphrase Mode, `SIGKILL` Watchdog, `session.json` recovery, and Locked-File Deferred Reaper).

---

## Command-Line Options

For automated workflows, scripts, or advanced users, `create_burner.py` supports CLI flags:

| Flag | Short | Type | Default | Description |
|---|---|---|---|---|
| `--source` | `-s` | `string` | *None* | Path to the folder containing source files to package (recursive). |
| `--output` | `-o` | `string` | `./Burner_<name>` | Output directory path for the generated Burner folder. |
| `--timer` | `-t` | `int` | `60` | Number of seconds files remain accessible. |
| `--password` | `-p` | `flag` | `False` | Protect with a passphrase (`PBKDF2-HMAC-SHA256`, zero-key-on-disk). |
| `--zip` | `-z` | `flag` | `False` | Also generate a distributable `.zip` archive. |
| `--safe` | | `flag` | `False` | **Safe Mode**: Leaves the encrypted payload intact for repeated testing. |

### Examples

**Passphrase-protected 45-second Burner folder with `.zip` export:**
```powershell
python create_burner.py --source ./test_source_files --output ./Burner_Confidential --timer 45 --password --zip
```

**Safe Mode (keep encrypted payload for repeated testing):**
```powershell
python create_burner.py --source ./test_source_files --output ./Burner_Test --timer 15 --safe
```

### Running Automated Tests
```powershell
pip install pytest
python -m pytest -v
```

---

## How to Share & Distribute (.zip)

To share a Burner folder with a recipient:

### 1. Compress the Folder to `.zip`
- **Windows GUI**: Right-click the generated burner folder (e.g., `Burner_test_source_files`) $\rightarrow$ **Compress to ZIP file**.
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
| **After Countdown** | **Purged** (`rmtree`) | **Purged** (`rmtree`) | **Key erased; Tombstone written** | **Preserved** |
| **Subsequent Runs** | Does not exist | Does not exist | Prints "Expired & Destroyed" | Preserved |

---

## Cryptographic & Security Design

- **Cipher**: **AES-256-GCM** (`cryptography.hazmat.primitives.ciphers.aead.AESGCM`) with a fresh 12-byte random nonce per file for authenticated encryption (confidentiality + integrity).
- **Key Management**:
  - **Passphrase Mode (`--password`)**: Derives the 256-bit key at runtime using `PBKDF2-HMAC-SHA256` (600,000 iterations, 16-byte random salt). No key or password is ever stored on disk.
  - **Embedded Mode (default)**: Generates a random 256-bit key stored in `launcher.py` and overwritten with a tombstone upon expiration.
- **Crash, `SIGKILL`, & Locked-File Recovery**:
  - Active sessions write non-sensitive wall-clock metadata (`session_id`, `expires_at`, `temp_dir`) to `session.json` and spawn a detached **watchdog process** that purges `%TEMP%` and burns `payload/` even if `launcher.py` is force-killed (`kill -9` / Task Manager).
  - If an external application (e.g., Excel) holds an exclusive Windows file lock (`WinError 32`) past the countdown, a detached **deferred temp reaper** polls until the app closes and deletes the remaining temp directory automatically.
  - If power is lost, `session.json` triggers cleanup on the next launch.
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
On Windows, apps like Excel hold an exclusive file lock (`WinError 32`), preventing immediate deletion while open. `launcher.py` immediately burns `payload/` and the encryption key, prints `PARTIAL (DEFERRED_REAPER_ARMED)`, and spawns a detached background reaper that deletes the remaining `%TEMP%` files automatically as soon as you close the app.

#### Q: Why didn't the Burner folder delete itself entirely?
Operating systems (especially Windows) hold open file locks on the currently executing script and the current working directory. Deleting the parent directory while inside it causes OS access errors (`WinError 32`). Leaving the folder preserved with an empty payload and a tombstone notice ensures 100% clean, error-free execution while guaranteeing total data destruction.

---

## License

Prototype released for research and educational purposes under the MIT License.
