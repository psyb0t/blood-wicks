"""Check the blood-wicks binary against wickworks on real bars.

Each fixtures/cases/<group>.json file maps output keys to indicator specs, exactly as a
request's `indicators` object does. For every bar file in fixtures/bars/, the binary and
wickworks compute the same request and the two responses are compared value by value: the same
keys, the same list lengths, the same nulls, equal strings and booleans, and numbers within
RELATIVE_TOLERANCE.

Usage: python -m tests.parity [--group NAME ...] [--fixture NAME ...] [--show N]
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from tests.errors import CliError
from tests.logs import ROOT, configure_logging

logger = logging.getLogger(__name__)

BARS_DIR = ROOT / "fixtures" / "bars"
CASES_DIR = ROOT / "fixtures" / "cases"
DEFAULT_BINARY = ROOT / ".build" / "wicks"
RELATIVE_TOLERANCE = 1e-9
# Values this close to zero are compared absolutely: a relative error means nothing there.
# With RELATIVE_TOLERANCE this allows a 1e-15 difference, a few rounding steps around 0.0.
ABSOLUTE_FLOOR = 1e-6
CLI_TIMEOUT_SECONDS = 300
DEFAULT_SHOWN_DIFFERENCES = 5


@dataclass
class Differences:
    paths: list[str] = field(default_factory=list)
    count: int = 0
    worst_relative: float = 0.0

    def add(self, path: str, detail: str) -> None:
        self.count += 1
        self.paths.append(f"{path}: {detail}")


def labels(bars_path: Path) -> tuple[str, str]:
    """Symbol and timeframe from a fixture name such as eurusd_h1_5000."""
    symbol, timeframe, *_ = bars_path.stem.split("_")
    return symbol.upper(), timeframe.upper()


def run_blood(binary: Path, bars_path: Path, indicators: dict[str, Any]) -> dict[str, Any]:
    symbol, timeframe = labels(bars_path)
    command = [
        str(binary),
        "compute",
        str(bars_path),
        "--indicators",
        json.dumps(indicators),
        "--symbol",
        symbol,
        "--timeframe",
        timeframe,
    ]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=CLI_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise CliError(f"run {binary.name} on {bars_path.name}") from err
    if done.returncode != 0:
        raise CliError(
            f"{binary.name} exited {done.returncode} on {bars_path.name}: {done.stderr.strip()}"
        )
    result: dict[str, Any] = json.loads(done.stdout)
    return result


def run_wickworks(bars_path: Path, indicators: dict[str, Any]) -> dict[str, Any]:
    """The response wickworks' POST / would send, built the way its server builds it."""
    from numpyencoder import NumpyEncoder
    from wickworks.compute import compute_dataframe
    from wickworks.server import _camelize_keys

    symbol, timeframe = labels(bars_path)
    # The default C parser can be an ulp off; wickworks' server parses the JSON body exactly.
    df = pd.read_csv(bars_path, float_precision="round_trip")
    df["datetime"] = pd.to_datetime(df["time"], unit="s", utc=True)
    result = compute_dataframe(df, indicators=indicators, timeframe=timeframe, symbol=symbol)
    body: dict[str, Any] = _camelize_keys(json.loads(json.dumps(result, cls=NumpyEncoder)))
    return body


def compare(path: str, got: Any, want: Any, out: Differences) -> None:
    if isinstance(want, bool) or isinstance(got, bool):
        if got is not want:
            out.add(path, f"got {got!r}, want {want!r}")
        return
    if isinstance(want, (int, float)) and isinstance(got, (int, float)):
        compare_numbers(path, float(got), float(want), out)
        return
    if isinstance(want, dict) and isinstance(got, dict):
        for key in sorted(want.keys() - got.keys()):
            out.add(f"{path}.{key}", "missing")
        for key in sorted(got.keys() - want.keys()):
            out.add(f"{path}.{key}", "unexpected")
        for key in want.keys() & got.keys():
            compare(f"{path}.{key}", got[key], want[key], out)
        return
    if isinstance(want, list) and isinstance(got, list):
        if len(got) != len(want):
            out.add(path, f"length {len(got)}, want {len(want)}")
        for index, (got_item, want_item) in enumerate(zip(got, want, strict=False)):
            compare(f"{path}[{index}]", got_item, want_item, out)
        return
    if got != want:
        out.add(path, f"got {got!r}, want {want!r}")


def compare_numbers(path: str, got: float, want: float, out: Differences) -> None:
    if math.isnan(got) and math.isnan(want):
        return
    error = abs(got - want) / max(abs(want), ABSOLUTE_FLOOR)
    out.worst_relative = max(out.worst_relative, error)
    if error > RELATIVE_TOLERANCE:
        out.add(path, f"got {got!r}, want {want!r} (relative {error:.3g})")


def check(binary: Path, bars_path: Path, group: str, cases: dict[str, Any], shown: int) -> int:
    """Compare one group on one fixture. Returns the number of outputs that differ."""
    fields: dict[str, Any] = {"fixture": bars_path.stem, "group": group}
    try:
        blood = run_blood(binary, bars_path, cases)
    except CliError as err:
        logger.error("blood-wicks failed", exc_info=err, extra=fields)
        return len(cases)
    python = run_wickworks(bars_path, cases)
    failed = 0
    for key in python:
        out = Differences()
        compare(key, blood.get(key), python[key], out)
        output_fields = {**fields, "output": key, "worst_relative": out.worst_relative}
        if not out.count:
            logger.debug("match", extra=output_fields)
            continue
        failed += 1
        logger.error(
            "mismatch",
            extra={**output_fields, "differences": out.count, "first": out.paths[:shown]},
        )
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", action="append", help="a fixtures/cases file stem")
    parser.add_argument("--fixture", action="append", help="a fixtures/bars file stem")
    parser.add_argument("--show", type=int, default=DEFAULT_SHOWN_DIFFERENCES)
    args = parser.parse_args()
    configure_logging("parity")
    binary = Path(os.environ.get("WICKS_BINARY", DEFAULT_BINARY))
    groups = sorted(CASES_DIR.glob("*.json"))
    fixtures = sorted(BARS_DIR.glob("*.csv"))
    if args.group:
        groups = [path for path in groups if path.stem in args.group]
    if args.fixture:
        fixtures = [path for path in fixtures if path.stem in args.fixture]
    failed = 0
    checked = 0
    for group_path in groups:
        cases = json.loads(group_path.read_text())
        for bars_path in fixtures:
            failed += check(binary, bars_path, group_path.stem, cases, args.show)
            checked += len(cases)
    logger.info("parity done", extra={"checked": checked, "failed": failed})
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
