# Contributing to Burner Folder

Thank you for your interest in contributing to **Burner Folder (Project BurntWood)**! Contributions, bug reports, and documentation improvements are all welcome.

Please note that this project is released with a [Code of Conduct](CODE_OF_CONDUCT.md). By participating in this project, you agree to abide by its terms.

## Reporting Security Issues

If you believe you have found a security vulnerability, **please do not open a public issue**. Follow the instructions in [SECURITY.md](SECURITY.md) to report it privately.

## Development Setup

1. **Fork and clone** the repository:
   ```bash
   git clone https://github.com/Kishore-version01/burner-folder.git
   cd burner-folder
   ```
2. **Create a virtual environment** (recommended):
   ```bash
   python -m venv .venv
   ```
   Activate it:
   - **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
   - **macOS / Linux:** `source .venv/bin/activate`
3. **Install runtime and development dependencies:**
   ```bash
   pip install -r requirements-dev.txt
   ```

## Running Tests & Quality Checks

Before opening a pull request, run the test suite and linters locally:

```bash
python -m pytest -v
ruff check .
ruff format --check .
pylint create_burner.py launcher_template.py tests/test_burner_lifecycle.py
```

> **Platform note:** Tests that verify Windows mandatory file locking (`WinError 32`) and the deferred reaper skip automatically on macOS and Linux. All other lifecycle, encryption, watchdog, and recovery tests run cross-platform.

For manual edge-case verification, see [docs/testing-guide.md](docs/testing-guide.md).

## Making Changes

1. Create a focused branch from `main` (e.g., `git checkout -b feat/short-description` or `fix/short-description`).
2. Keep pull requests small and focused on a single concern.
3. **Keep `launcher_template.py` standalone:** Generated Burner folders copy only `launcher_template.py` (with placeholders replaced). Do not add imports from other project modules into `launcher_template.py`.
4. **Never commit generated artifacts:** Generated `Burner*/` folders, `.zip` archives, `*.enc` payloads, and `session.json` are gitignored—please keep them out of commits.
5. **Security & behavior changes:** If your change affects encryption, key management, cleanup, crash recovery, or failure modes, update [docs/threat-model.md](docs/threat-model.md) and add tests in `tests/test_burner_lifecycle.py`.
6. **Commit style:** Short, imperative commit messages (e.g., `fix: handle empty passphrase in non-interactive mode`).

## Submitting a Pull Request

1. Push your branch to your fork and open a pull request against `main`.
2. Fill out the pull request checklist.
3. Ensure all CI checks (pytest, ruff, pylint) pass.
