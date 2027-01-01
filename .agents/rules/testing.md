# Testing

- **TEST1** `make test` runs the Blood unit tests and the output, error and server parity checks. All of it must pass.
- **TEST2** A new output gets cases in `fixtures/cases/`; a new refusal gets cases in `fixtures/error_cases/`.
- **TEST3** Unit tests are `test` blocks or `*_tests.blood` files next to the code.
- **TEST4** Tests need no network. Bar files in `fixtures/bars/` are committed; only `make fixtures-fetch` downloads data.
- **TEST5** Output parity uses a relative tolerance of 1e-9, measured against at least 1e-6 (`ABSOLUTE_FLOOR`), so values near zero get an absolute tolerance of 1e-15. Do not loosen either to make a case pass.
- **TEST6** Python under `tests/` and `scripts/` passes `ruff check`, `ruff format --check` and `mypy` (`make lint`). Scripts under `tests/` log through `tests/logs.py`.
