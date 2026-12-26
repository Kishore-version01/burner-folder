## Summary

<!-- Briefly describe what this PR changes and why. -->

## Related Issues

<!-- e.g., Fixes #12 -->

## Type of Change

- [ ] Bug fix
- [ ] New feature
- [ ] Documentation update
- [ ] Refactor / chore / CI

## Checklist

- [ ] `python -m pytest -v` passes locally
- [ ] `ruff check .` and `ruff format --check .` pass
- [ ] `pylint create_burner.py launcher_template.py tests/test_burner_lifecycle.py` passes
- [ ] `launcher_template.py` remains standalone (no imports from other repo modules)
- [ ] No generated artifacts (`Burner*/`, `*.enc`, `*.zip`, `session.json`) are committed
- [ ] `docs/threat-model.md` and/or `README.md` updated if behavior or security guarantees changed
