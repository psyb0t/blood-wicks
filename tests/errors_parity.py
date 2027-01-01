"""Check that blood-wicks accepts and refuses exactly what wickworks does.

Each fixtures/error_cases/*.json file is a list of cases. A case has a `name` and one of:

- `indicators` (or `indicatorsText`, raw JSON): run over the first `bars` bars of a real fixture
  through wickworks' compute_dataframe and through the binary. Both must refuse with the same
  message and, for insufficient bars, the same deficits, or both must accept and answer with the
  same keys in the same order.
- `body` (or `bodyText`): a whole request. Both must accept or refuse it, and a refused body
  that is valid JSON must give Pydantic's ValidationError text. tests.server_parity compares the
  422 bodies, JSON decode errors included.
- `symbol` or `timeframe` beside `indicators`: the labels of a CSV request, accept or refuse.

An `indicators` case may set `minBars`, the MIN_BARS both sides run with. Any other exception
from wickworks' code is the refusal its server answers with HTTP 500, "indicator computation
failed", and its MCP tool with the exception's text. The binary must refuse with that text.

`accepted` says which outcome the case is about. After the table, the bar requirement of every
type is compared with wickworks' required_bars.

Usage: python -m tests.errors_parity [--case-file NAME ...]
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import ValidationError
from wickworks.compute import compute_dataframe
from wickworks.errors import (
    InsufficientBarsError,
    InvalidIndicatorSpecError,
    UnknownIndicatorError,
)
from wickworks.registry import INDICATORS
from wickworks.requirements import required_bars
from wickworks.schemas import ComputeRequest

from tests.errors import CliError
from tests.logs import ROOT, configure_logging

logger = logging.getLogger(__name__)

CASES_DIR = ROOT / "fixtures" / "error_cases"
BARS_FILE = ROOT / "fixtures" / "bars" / "eurusd_h1_5000.csv"
DEFAULT_BINARY = ROOT / ".build" / "wicks"
DEFAULT_BARS = 100
CLI_TIMEOUT_SECONDS = 300
CLI_REFUSED = 1

UNKNOWN_INDICATOR = "unknown_indicator"
INVALID_INDICATOR = "invalid_indicator"
INVALID_REQUEST = "invalid_request"
INSUFFICIENT_BARS = "insufficient_bars"
COMPUTATION_FAILED = "computation_failed"
MIN_BARS_VARIABLE = "MIN_BARS"
# A spec that is neither true nor an object is refused by wickworks' schema (HTTP 422) before
# _normalize_spec sees it, so the binary files it under the request.
SPEC_SHAPE_MARKER = "spec must be true or an object"


@dataclass
class Outcome:
    """What one side did with a request."""

    error: str = ""
    message: str = ""
    available: int = 0
    deficits: list[dict[str, Any]] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return not self.error


def run_binary(binary: Path, arguments: list[str], min_bars: int | None = None) -> Outcome:
    environment = dict(os.environ)
    if min_bars is not None:
        environment[MIN_BARS_VARIABLE] = str(min_bars)
    try:
        done = subprocess.run(
            [str(binary), "compute", *arguments],
            capture_output=True,
            text=True,
            timeout=CLI_TIMEOUT_SECONDS,
            check=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise CliError(f"run {binary.name}") from err
    if done.returncode not in (0, CLI_REFUSED):
        raise CliError(f"{binary.name} exited {done.returncode}: {done.stderr.strip()[:500]}")
    try:
        if done.returncode == 0:
            return Outcome(keys=list(json.loads(done.stdout)))
        refusal = json.loads(done.stderr)
    except json.JSONDecodeError as err:
        raise CliError(f"{binary.name} did not answer with JSON: {done.stderr[:500]}") from err
    return Outcome(
        error=refusal["error"],
        message=refusal["message"],
        available=refusal.get("available", 0),
        deficits=refusal.get("deficits", []),
    )


def run_wickworks(
    bars_path: Path,
    indicators: dict[str, Any],
    min_bars: int | None = None,
) -> Outcome:
    # Imported here: the module configures logging on import, which must not beat ours.
    from wickworks import requirements
    from wickworks.server import _camelize_keys

    # As in tests.parity: the default C parser can be an ulp off.
    df = pd.read_csv(bars_path, float_precision="round_trip")
    df["datetime"] = pd.to_datetime(df["time"], unit="s", utc=True)
    default_min_bars = requirements.MIN_BARS
    if min_bars is not None:
        requirements.MIN_BARS = min_bars
    try:
        result = compute_dataframe(df, indicators=indicators)
    except UnknownIndicatorError as err:
        return Outcome(error=UNKNOWN_INDICATOR, message=str(err))
    except InvalidIndicatorSpecError as err:
        return Outcome(error=INVALID_INDICATOR, message=str(err))
    except InsufficientBarsError as err:
        return Outcome(
            error=INSUFFICIENT_BARS,
            message=str(err),
            available=err.available,
            deficits=err.deficits,
        )
    # Broad on purpose: wickworks' server answers every other exception with HTTP 500, and its
    # MCP tool with the exception's text, which the binary prints.
    except Exception as err:  # noqa: BLE001
        logger.debug("wickworks raised", extra={"exception": type(err).__name__})
        return Outcome(error=COMPUTATION_FAILED, message=str(err))
    finally:
        requirements.MIN_BARS = default_min_bars
    return Outcome(keys=list(_camelize_keys(result)))


def schema_refusal(body: Any) -> str:
    """Pydantic's ValidationError text for the body, empty when the schema accepts it."""
    try:
        ComputeRequest.model_validate(body)
    except ValidationError as err:
        logger.debug("schema refused", extra={"error_count": err.error_count()})
        return str(err)
    return ""


def schema_accepts(body: Any) -> bool:
    return not schema_refusal(body)


def cut_bars(directory: Path, count: int) -> Path:
    """A CSV holding the header and the first `count` bars of the source fixture."""
    path = directory / f"cut_h1_{count}.csv"
    if not path.exists():
        lines = BARS_FILE.read_text().splitlines(keepends=True)
        path.write_text("".join(lines[: count + 1]))
    return path


def check_indicators(binary: Path, directory: Path, case: dict[str, Any]) -> list[str]:
    text = case.get("indicatorsText") or json.dumps(case["indicators"])
    bars_path = cut_bars(directory, case.get("bars", DEFAULT_BARS))
    min_bars = case.get("minBars")
    want = run_wickworks(bars_path, json.loads(text), min_bars)
    got = run_binary(binary, [str(bars_path), "--indicators", text], min_bars)
    problems: list[str] = []
    if want.accepted != case.get("accepted", False):
        problems.append(f"the case is wrong about wickworks: {want.error} {want.message}")
    if want.accepted != got.accepted:
        problems.append(f"accepted: got {got.accepted} ({got.message}), want {want.accepted}")
        return problems
    if got.message != want.message:
        problems.append(f"message: got {got.message!r}, want {want.message!r}")
    expected_codes = {want.error}
    if SPEC_SHAPE_MARKER in want.message:
        expected_codes = {INVALID_REQUEST}
    if got.error not in expected_codes:
        problems.append(f"error: got {got.error!r}, want {want.error!r}")
    if (got.available, got.deficits) != (want.available, want.deficits):
        problems.append(f"deficits: got {got.deficits}, want {want.deficits}")
    if got.keys != want.keys:
        problems.append(f"keys: got {got.keys}, want {want.keys}")
    return problems


def check_accepts(got: Outcome, want: bool, case: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if want != case.get("accepted", False):
        problems.append(f"the case is wrong about wickworks: accepted {want}")
    if got.accepted != want:
        problems.append(f"accepted: got {got.accepted} ({got.message}), want {want}")
    if not got.accepted and got.error != INVALID_REQUEST:
        problems.append(f"error: got {got.error!r}, want {INVALID_REQUEST!r}")
    return problems


def check_body(binary: Path, directory: Path, case: dict[str, Any]) -> list[str]:
    text = case.get("bodyText") or json.dumps(case["body"])
    path = directory / "request.json"
    path.write_bytes(text.encode())
    try:
        # FastAPI hands json.loads the raw bytes, which also skips a byte order mark.
        body = json.loads(text.encode())
    except json.JSONDecodeError as err:
        # tests.server_parity compares the 422 body FastAPI writes for these.
        logger.debug("body is not JSON", extra={"reason": err.msg})
        return check_accepts(run_binary(binary, [str(path)]), False, case)
    refusal = schema_refusal(body)
    got = run_binary(binary, [str(path)])
    problems = check_accepts(got, not refusal, case)
    # The binary reads only an object as a request; anything else is a CSV to it.
    if isinstance(body, dict) and refusal and not got.accepted and got.message != refusal:
        problems.append(f"message: got {got.message!r}, want {refusal!r}")
    return problems


def check_labels(binary: Path, directory: Path, case: dict[str, Any]) -> list[str]:
    labels = {name: case[name] for name in ("symbol", "timeframe") if name in case}
    arguments = [
        str(cut_bars(directory, DEFAULT_BARS)),
        "--indicators",
        json.dumps(case["indicators"]),
    ]
    for name, value in labels.items():
        arguments += [f"--{name}", value]
    want = schema_accepts({"bars": [], "indicators": case["indicators"], **labels})
    return check_accepts(run_binary(binary, arguments), want, case)


def check_case(binary: Path, directory: Path, case: dict[str, Any]) -> list[str]:
    if "body" in case or "bodyText" in case:
        return check_body(binary, directory, case)
    if "symbol" in case or "timeframe" in case:
        return check_labels(binary, directory, case)
    return check_indicators(binary, directory, case)


def check_requirements(binary: Path, directory: Path) -> tuple[int, int]:
    """Compare every type's bar requirement, read from the deficits of a request with no bars.

    Returns the number of requirements checked and the number that differ.
    """
    cases = json.loads((CASES_DIR / "requirements.json").read_text())
    no_bars = cut_bars(directory, 0)
    checked = 0
    failed = 0
    for case in cases:
        if case.get("accepted"):
            continue
        indicators = case["indicators"]
        got = run_binary(binary, [str(no_bars), "--indicators", json.dumps(indicators)])
        required = {deficit["outputKey"]: deficit["required"] for deficit in got.deficits}
        for key, spec in indicators.items():
            params = {} if spec is True else dict(spec)
            kind = params.pop("type", key)
            want = required_bars(kind, params)
            checked += 1
            if required.get(key) == want:
                continue
            failed += 1
            logger.error(
                "requirement mismatch",
                extra={"case": case["name"], "output": key, "got": required.get(key), "want": want},
            )
    defaults = set(cases[0]["indicators"])
    if defaults != set(INDICATORS):
        failed += 1
        logger.error("types not covered", extra={"missing": sorted(set(INDICATORS) - defaults)})
    return checked, failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-file", action="append", help="a fixtures/error_cases file stem")
    args = parser.parse_args()
    configure_logging("errors_parity")
    binary = Path(os.environ.get("WICKS_BINARY", DEFAULT_BINARY))
    paths = sorted(CASES_DIR.glob("*.json"))
    if args.case_file:
        paths = [path for path in paths if path.stem in args.case_file]
    checked = 0
    failed = 0
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        for path in paths:
            for case in json.loads(path.read_text()):
                checked += 1
                fields: dict[str, Any] = {"case_file": path.stem, "case": case["name"]}
                try:
                    problems = check_case(binary, directory, case)
                except CliError as err:
                    failed += 1
                    logger.error("blood-wicks failed", exc_info=err, extra=fields)
                    continue
                if not problems:
                    logger.debug("match", extra=fields)
                    continue
                failed += 1
                logger.error("mismatch", extra={**fields, "problems": problems})
        requirements, wrong = check_requirements(binary, directory)
    logger.info(
        "errors parity done",
        extra={
            "cases": checked,
            "failed_cases": failed,
            "requirements": requirements,
            "failed_requirements": wrong,
        },
    )
    return 1 if failed or wrong else 0


if __name__ == "__main__":
    sys.exit(main())
