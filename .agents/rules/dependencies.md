# Dependencies

- **DEP1** Blood packages are locked in `package.lock`; regenerate it with `make blood-lock`.
- **DEP2** Python verification dependencies are pinned exactly in `pyproject.toml` and locked in `uv.lock` with an `exclude-newer` date; regenerate with `make pkg-lock`.
- **DEP3** Documentation dependencies are installed from `website/pnpm-lock.yaml` with `--frozen-lockfile` and `--ignore-scripts`; `make docs-audit` audits them.
- **DEP4** A new library compiled into the binary gets an entry in `THIRD_PARTY.md` and its license in `LICENSES/`.
