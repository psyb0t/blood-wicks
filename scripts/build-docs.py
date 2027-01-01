"""Build the documentation site and derive its agent indexes from the Markdown in docs/."""

import json
import logging
import logging.handlers
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://psyb0t.github.io/blood-wicks/"
DOCS = (
    "index",
    "deployment",
    "configuration",
    "cli",
    "library",
    "api",
    "indicators",
    "smc",
    "mcp",
    "agent-integrations",
    "security",
    "troubleshooting",
    "architecture",
    "compatibility",
    "development",
)
SITE_INPUTS = ("docusaurus.config.mjs", "sidebars.mjs", "package.json", "src")
DEPENDENCIES = "/opt/docs-deps/node_modules"
FRONTMATTER_MARKER = "---\n"
SUMMARY = (
    "blood-wicks computes technical indicators and market-structure objects from OHLCV bars, "
    "as an HTTP and MCP server, a command-line tool and a Blood library."
)
DOC_LINK = re.compile(r"\]\(\./([a-z0-9-]+)\.md(#[a-z0-9-]+)?\)")
LOG_FILE = ROOT / ".logs" / "build-docs.log"
LOG_FILE_BYTES = 1_000_000
LOG_FILE_BACKUPS = 3

logger = logging.getLogger(__name__)


class JsonLines(logging.Formatter):
    """One JSON object per record. The docs image carries no third-party Python packages."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "file": record.filename,
            "line": record.lineno,
            "func": record.funcName,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def configure_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stderr),
        logging.handlers.RotatingFileHandler(
            LOG_FILE, maxBytes=LOG_FILE_BYTES, backupCount=LOG_FILE_BACKUPS
        ),
    ]
    for handler in handlers:
        handler.setFormatter(JsonLines())
    logging.basicConfig(level=logging.INFO, handlers=handlers)


def split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    _, header, body = text.split(FRONTMATTER_MARKER, 2)
    fields = dict(line.split(": ", 1) for line in header.splitlines())
    return {key: value.strip('"') for key, value in fields.items()}, body.strip()


def page_url(name: str) -> str:
    if name == "index":
        return SITE
    return f"{SITE}{name}/"


def absolute_link(match: re.Match[str]) -> str:
    return f"]({SITE}{match[1]}.md{match[2] or ''})"


def write_agent_files(static: Path) -> None:
    index = ["# blood-wicks", "", f"> {SUMMARY}", "", "## Documentation", ""]
    full = ["# blood-wicks documentation", ""]
    searchable = []
    for name in DOCS:
        filename = f"{name}.md"
        metadata, body = split_frontmatter((ROOT / "docs" / filename).read_text(encoding="utf-8"))
        body = DOC_LINK.sub(absolute_link, body)
        title = metadata["title"]
        description = metadata["description"]
        index.append(f"- [{title}]({SITE}{filename}): {description}")
        (static / filename).write_text(body + "\n", encoding="utf-8")
        full.extend((f"## {title}", "", f"Source: {page_url(name)}", "", body, ""))
        searchable.append(
            {
                "title": title,
                "description": description,
                "path": "/" if name == "index" else f"/{name}/",
                "text": body,
            }
        )

    index.extend(("", "## Optional", "", f"- [Full documentation]({SITE}llms-full.txt)"))
    (static / "search-data.json").write_text(json.dumps(searchable), encoding="utf-8")
    (static / "llms.txt").write_text("\n".join(index) + "\n", encoding="utf-8")
    (static / "llms-full.txt").write_text("\n".join(full), encoding="utf-8")


def build() -> None:
    pages = sorted(path.stem for path in (ROOT / "docs").glob("*.md"))
    if pages != sorted(DOCS):
        raise ValueError(f"DOCS and docs/*.md differ: {sorted(set(pages) ^ set(DOCS))}")

    with TemporaryDirectory(prefix="blood-wicks-site-") as work:
        staging = Path(work)
        site = staging / "website"
        site.mkdir()
        shutil.copytree(ROOT / "docs", staging / "docs")
        for name in SITE_INPUTS:
            source = ROOT / "website" / name
            if source.is_dir():
                shutil.copytree(source, site / name)
                continue
            shutil.copyfile(source, site / name)
        (site / "node_modules").symlink_to(DEPENDENCIES, target_is_directory=True)
        static = site / "static"
        static.mkdir()
        write_agent_files(static)
        subprocess.run(
            ["node", "node_modules/@docusaurus/core/bin/docusaurus.mjs", "build"],
            cwd=site,
            check=True,
        )

        destination = ROOT / "website" / "build"
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(site / "build", destination)
    logger.info("documentation site built")


def main() -> int:
    configure_logging()
    try:
        build()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError):
        logger.exception("documentation build failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
