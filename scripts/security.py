"""Scan the source distribution for secrets, leaving out local, scratch and build files."""

import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
IGNORED = shutil.ignore_patterns(
    ".git",
    ".build",
    ".research_files",
    ".testing",
    ".venv",
    ".plan",
    ".logs",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "node_modules",
    ".pnpm-store",
    ".docusaurus",
    "build",
    "git-update.sh*",
    "sec.sarif",
    ".env",
    ".env.*",
    "*.local.json",
)

with TemporaryDirectory(prefix="blood-wicks-scan-") as directory:
    source = Path(directory) / "source"
    shutil.copytree(ROOT, source, ignore=IGNORED, symlinks=True)
    subprocess.run(
        [
            "gitleaks",
            "dir",
            "--redact",
            "--config",
            ".gitleaks.toml",
            "--report-format",
            "sarif",
            "--report-path",
            str(ROOT / "sec.sarif"),
            ".",
        ],
        cwd=source,
        check=True,
    )
