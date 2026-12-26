"""Create standalone AES-256-GCM encrypted, self-destructing Burner folders."""

import argparse
import getpass
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PBKDF2_ITERATIONS = 600_000
NONCE_SIZE = 12


def validate_source_output_paths(source_path: Path, output_path: Path) -> str | None:
    """Returns an error message when source and output paths overlap, else None."""
    resolved_source = source_path.resolve()
    resolved_output = output_path.resolve()
    if resolved_output == resolved_source:
        return "Output folder must be different from the source folder."
    if resolved_output.is_relative_to(resolved_source):
        return "Output folder cannot be inside the source folder."
    if resolved_source.is_relative_to(resolved_output):
        return "Source folder cannot be inside the output folder."
    return None


def prepare_output_directory(output_path: Path, force: bool) -> str | None:
    """Validates the output target; removes a non-empty target when force is set."""
    if not output_path.exists():
        return None
    if not output_path.is_dir():
        return f"Output path exists and is not a directory: {output_path}"
    if any(output_path.iterdir()):
        if not force:
            return (
                f"Output folder already exists and is not empty: {output_path} "
                "(use --force to overwrite)"
            )
        shutil.rmtree(output_path)
    return None


def derive_key_from_password(
    password: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS
) -> bytes:
    """Derives a 256-bit AES key from a passphrase using PBKDF2-HMAC-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(password.encode("utf-8"))


def encrypt_bytes(plaintext: bytes, key: bytes) -> bytes:
    """Encrypts data with AES-256-GCM using a fresh 12-byte random nonce."""
    nonce = os.urandom(NONCE_SIZE)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, None)
    return nonce + ciphertext


# Standalone packager config: many arguments/locals by design; refactor deferred.
# pylint: disable=too-many-arguments, too-many-positional-arguments, too-many-locals
def create_burner_package(
    source_path: Path,
    output_path: Path,
    countdown_seconds: int,
    burn_after_reading: bool = True,
    password: str | None = None,
    create_zip: bool = False,
    force: bool = False,
):
    """Packages source files (recursively) into a standalone AES-256-GCM Burner Folder."""
    path_error = validate_source_output_paths(source_path, output_path)
    if path_error:
        print(f"[ERROR] {path_error}")
        sys.exit(1)
    require_password = password is not None
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    print("\n" + "=" * 65)
    print(" CREATING BURNER FOLDER PACKAGE (AES-256-GCM)")
    print("=" * 65)
    print(f"Source Folder     : {source_path}")
    print(f"Destination Folder: {output_path}")
    print(f"Countdown Window  : {countdown_seconds} seconds")
    encryption_mode = (
        "PBKDF2-HMAC-SHA256 + AES-256-GCM (Zero-key-on-disk)"
        if require_password
        else "AES-256-GCM (Embedded key)"
    )
    destruct_mode = (
        "PERMANENT BURN (Wipes files & keys)" if burn_after_reading else "SAFE (Keep payload)"
    )
    print(f"Encryption Mode   : {encryption_mode}")
    print(f"Self-Destruct Mode: {destruct_mode}")
    print("=" * 65)

    files = sorted(f for f in source_path.rglob("*") if f.is_file())
    if not files:
        print(f"[ERROR] No files found in source folder: {source_path}")
        sys.exit(1)

    try:
        output_error = prepare_output_directory(output_path, force)
    except OSError as exc:
        print(f"[ERROR] Could not prepare output folder: {exc}")
        sys.exit(1)
    if output_error:
        print(f"[ERROR] {output_error}")
        sys.exit(1)

    payload_dir = output_path / "payload"
    payload_dir.mkdir(parents=True, exist_ok=True)

    # 1. Derive or generate 256-bit AES key
    if require_password:
        salt = os.urandom(16)
        key = derive_key_from_password(password, salt, PBKDF2_ITERATIONS)
        embedded_key_hex = ""
        salt_hex = salt.hex()
    else:
        key = AESGCM.generate_key(bit_length=256)
        embedded_key_hex = key.hex()
        salt_hex = ""

    # 2. Encrypt source files recursively, preserving directory structure
    print(f"\n[1/3] Encrypting {len(files)} file(s) into payload/...")
    for file_path in files:
        rel_path = file_path.relative_to(source_path)
        dest_file = payload_dir / rel_path.with_name(f"{rel_path.name}.enc")
        dest_file.parent.mkdir(parents=True, exist_ok=True)

        encrypted = encrypt_bytes(file_path.read_bytes(), key)
        dest_file.write_bytes(encrypted)
        print(
            f"  [OK] Encrypted: {rel_path} -> payload/{rel_path.with_name(rel_path.name + '.enc')}"
        )

    # Clear key from local scope
    key = b""

    # 3. Generate pre-configured launcher.py from template
    print("\n[2/3] Generating launcher.py from template...")
    template_path = Path(__file__).resolve().parent / "launcher_template.py"
    if not template_path.exists():
        print(f"[ERROR] Missing template file: {template_path}")
        sys.exit(1)

    raw_template = template_path.read_text(encoding="utf-8")
    launcher_code = (
        raw_template.replace("__REQUIRE_PASSWORD__", repr(require_password))
        .replace("__EMBEDDED_KEY_HEX__", repr(embedded_key_hex))
        .replace("__SALT_HEX__", repr(salt_hex))
        .replace("__PBKDF2_ITERATIONS__", str(PBKDF2_ITERATIONS))
        .replace("__COUNTDOWN_SECONDS__", str(countdown_seconds))
        .replace("__BURN_AFTER_READING__", str(burn_after_reading))
        .replace("__CREATED_AT__", repr(created_at))
    )
    launcher_file = output_path / "launcher.py"
    launcher_file.write_text(launcher_code, encoding="utf-8")
    print(f"  [OK] Created: {launcher_file.name}")

    # 4. Optional .zip packaging
    zip_path = None
    if create_zip:
        print("\n[3/3] Creating distributable .zip archive...")
        archive_base = str(output_path)
        zip_file = shutil.make_archive(
            archive_base,
            "zip",
            root_dir=output_path.parent,
            base_dir=output_path.name,
        )
        zip_path = Path(zip_file)
        print(f"  [OK] Created archive: {zip_path.name}")
    else:
        print("\n[3/3] Finalizing...")

    print("\n" + "#" * 65)
    print(" [SUCCESS] BURNER FOLDER CREATED SUCCESSFULLY!")
    print("#" * 65)
    print(f"Folder location: {output_path}")
    if zip_path:
        print(f"ZIP archive    : {zip_path}")
    print(f"Total files    : {len(files)}")
    print(f"Access timer   : {countdown_seconds}s")
    print(f"Password lock  : {'ENABLED (PBKDF2-HMAC-SHA256)' if require_password else 'DISABLED'}")
    print(f"Self-destruct  : {'ENABLED (one-time burn)' if burn_after_reading else 'DISABLED'}")
    print("\nTo run or distribute this burner folder:")
    print(f'  cd "{output_path}"')
    print("  python launcher.py")
    print("#" * 65 + "\n")


def prompt_password() -> str:
    """Prompts for and confirms a passphrase without echoing."""
    while True:
        pwd = getpass.getpass("Enter passphrase to lock Burner folder: ")
        if not pwd:
            print("Passphrase cannot be empty.")
            continue
        confirm = getpass.getpass("Confirm passphrase: ")
        if pwd != confirm:
            print("Passphrases do not match. Please try again.")
            continue
        return pwd


def interactive_wizard():
    """Prompts the user for burner options and creates the package."""
    print("=" * 65)
    print(" BURNER FOLDER CREATION WIZARD")
    print("=" * 65)
    print("This wizard will package any folder into a self-destructing Burner folder.")
    print("Original files will remain untouched.")
    print("Use only on files you own or are authorized to share/destroy.\n")

    # 1. Source folder
    while True:
        raw_source = input("Enter path to source folder to burn: ").strip().strip('"').strip("'")
        if not raw_source:
            print("Please enter a valid directory path.")
            continue
        source_path = Path(raw_source).resolve()
        if not source_path.exists() or not source_path.is_dir():
            print(f"Directory not found: {source_path}. Please try again.")
            continue
        files = [f for f in source_path.rglob("*") if f.is_file()]
        if not files:
            print(f"No files found in '{source_path}'. Please select a folder with files.")
            continue
        print(f"-> Found {len(files)} file(s) in source directory (including subdirectories).\n")
        break

    # 2. Destination folder
    default_out_name = f"Burner_{source_path.name}"
    default_out_path = source_path.parent / default_out_name
    raw_output = (
        input(f"Enter destination path for Burner folder [default: {default_out_name}]: ")
        .strip()
        .strip('"')
        .strip("'")
    )
    output_path = default_out_path if not raw_output else Path(raw_output).resolve()

    path_error = validate_source_output_paths(source_path, output_path)
    if path_error:
        print(f"[ERROR] {path_error}")
        sys.exit(1)

    force = False
    if output_path.exists():
        if not output_path.is_dir():
            print(f"[ERROR] Output path exists and is not a directory: {output_path}")
            sys.exit(1)
        confirm = (
            input(
                f"Warning: '{output_path}' already exists. Overwrite contents? (y/n) [default: y]: "
            )
            .strip()
            .lower()
        )
        if confirm and not confirm.startswith("y"):
            print("Aborted.")
            sys.exit(0)
        force = True

    # 3. Countdown duration
    while True:
        raw_timer = input("Enter countdown timer in seconds [default: 60]: ").strip()
        if not raw_timer:
            countdown_seconds = 60
            break
        try:
            countdown_seconds = int(raw_timer)
            if countdown_seconds <= 0:
                print("Timer must be greater than 0.")
                continue
            break
        except ValueError:
            print("Please enter a valid whole number of seconds.")

    # 4. Password protection
    raw_pwd = (
        input("Protect with a passphrase (key never stored on disk)? (y/n) [default: n]: ")
        .strip()
        .lower()
    )
    password = prompt_password() if raw_pwd.startswith("y") else None

    # 5. Self-destruct mode
    raw_burn = (
        input("Permanently burn payload files & key after viewing? (y/n) [default: y]: ")
        .strip()
        .lower()
    )
    burn_after_reading = not raw_burn.startswith("n")

    # 6. Zip export
    raw_zip = input("Also create a .zip archive for sharing? (y/n) [default: n]: ").strip().lower()
    create_zip = raw_zip.startswith("y")

    create_burner_package(
        source_path,
        output_path,
        countdown_seconds,
        burn_after_reading,
        password,
        create_zip,
        force,
    )


def main():
    """Parses CLI arguments and creates a Burner Folder."""
    parser = argparse.ArgumentParser(
        description="Create a standalone self-destructing Burner Folder (AES-256-GCM)."
    )
    parser.add_argument("--source", "-s", type=str, help="Source folder containing files to burn.")
    parser.add_argument(
        "--output", "-o", type=str, help="Output destination for the burner folder."
    )
    parser.add_argument(
        "--timer", "-t", type=int, default=60, help="Countdown timer in seconds (default: 60)."
    )
    parser.add_argument(
        "--safe",
        action="store_true",
        help="Safe mode: keep payload and launcher on disk after timer.",
    )
    parser.add_argument(
        "--password",
        "-p",
        action="store_true",
        help="Protect with a passphrase (PBKDF2-HMAC-SHA256; zero-key-on-disk).",
    )
    parser.add_argument(
        "--zip", "-z", action="store_true", help="Also generate a distributable .zip archive."
    )
    parser.add_argument(
        "--force", action="store_true", help="Overwrite an existing non-empty output folder."
    )

    args = parser.parse_args()
    burn_after_reading = not args.safe

    if args.source:
        if args.timer <= 0:
            print("[ERROR] Timer must be greater than 0.")
            sys.exit(1)

        source_path = Path(args.source).resolve()
        if not source_path.exists() or not source_path.is_dir():
            print(f"[ERROR] Source folder does not exist: {source_path}")
            sys.exit(1)

        output_path = (
            Path(args.output).resolve()
            if args.output
            else source_path.parent / f"Burner_{source_path.name}"
        )
        path_error = validate_source_output_paths(source_path, output_path)
        if path_error:
            print(f"[ERROR] {path_error}")
            sys.exit(1)

        password = None
        if args.password:
            password = os.environ.get("BURNER_PASSWORD") or prompt_password()

        create_burner_package(
            source_path,
            output_path,
            args.timer,
            burn_after_reading,
            password,
            args.zip,
            args.force,
        )
    else:
        interactive_wizard()


if __name__ == "__main__":
    main()
