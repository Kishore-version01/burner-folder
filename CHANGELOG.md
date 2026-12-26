# Changelog

All notable changes to **Burner Folder (Project BurntWood)** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Open-source community health files: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, and `CHANGELOG.md`.
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) running `pytest`, `ruff`, and `pylint`.
- GitHub issue templates, pull request template, and Dependabot configuration.
- `[project]` metadata in `pyproject.toml`, `.editorconfig`, `.gitattributes`, `.pylintrc`, and `requirements-dev.txt`.

### Fixed
- Minor formatting fixes in `README.md` (closing italic marker and Unicode arrow).

## [0.2.0] - 2026-12-26

### Added
- Authenticated encryption with **AES-256-GCM** and fresh 12-byte random nonces per file.
- Optional **Passphrase Mode** (`--password`) using `PBKDF2-HMAC-SHA256` (600,000 iterations, 16-byte random salt) for zero-key-on-disk protection.
- Recursive directory packaging with path-traversal protection on extraction.
- Standalone `launcher_template.py` replacing inline code generation.
- Detached **watchdog process** to clean up `%TEMP%` and `payload/` on `SIGKILL` / abrupt termination.
- Detached **deferred reaper** for locked files on Windows (`WinError 32`).
- Crash and interruption recovery via schema-validated `session.json`.
- Structured burn audit report and tombstone overwrite of `launcher.py`.
- `--force` overwrite safety and source/output overlap validation.
- Non-interactive `BURNER_PASSWORD` and headless `BURNER_NO_EXPLORER` environment variables.
- Automated end-to-end test suite (`tests/test_burner_lifecycle.py`).
- Threat model (`docs/threat-model.md`) and manual testing guide (`docs/testing-guide.md`).

## [0.1.0] - Initial Release

### Added
- Initial experimental prototype for creating and running self-expiring local Burner folders.
- MIT License and initial README documentation.
