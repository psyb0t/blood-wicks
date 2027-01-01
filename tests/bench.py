"""Time blood-wicks against wickworks on the real fixtures.

For every 5000-bar fixture and every fixtures/cases group (plus all groups in one request), it
times the blood-wicks binary as a fresh process (reading the CSV, computing, writing the JSON)
and wickworks in-process and already warm (computing, encoding the JSON and camelCasing its keys,
which is the work its POST / does after parsing). The Python side is timed favorably on purpose:
blood-wicks has to be faster even so. Exits 1 when any case is not.

Usage: python -m tests.bench [--repeat N] [--group NAME ...]
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd

from tests.errors import CliError
from tests.logs import configure_logging
from tests.parity import BARS_DIR, CASES_DIR, CLI_TIMEOUT_SECONDS, DEFAULT_BINARY, labels

logger = logging.getLogger(__name__)

DEFAULT_REPEAT = 15
BENCH_FIXTURE_SUFFIX = "_5000"
ALL_GROUPS = "all"
MILLISECONDS = 1000.0


def time_blood(binary: Path, bars_path: Path, indicators: dict[str, Any], repeat: int) -> float:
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
    samples: list[float] = []
    for _ in range(repeat):
        started = time.perf_counter()
        try:
            done = subprocess.run(
                command,
                capture_output=True,
                timeout=CLI_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as err:
            raise CliError(f"run {binary.name} on {bars_path.name}") from err
        samples.append(time.perf_counter() - started)
        if done.returncode != 0:
            raise CliError(f"{binary.name} exited {done.returncode} on {bars_path.name}")
    return statistics.median(samples) * MILLISECONDS


def time_wickworks(bars_path: Path, indicators: dict[str, Any], repeat: int) -> float:
    from numpyencoder import NumpyEncoder
    from wickworks.compute import compute_dataframe
    from wickworks.server import _camelize_keys

    symbol, timeframe = labels(bars_path)
    df = pd.read_csv(bars_path, float_precision="round_trip")
    df["datetime"] = pd.to_datetime(df["time"], unit="s", utc=True)

    def once() -> None:
        result = compute_dataframe(df, indicators=indicators, timeframe=timeframe, symbol=symbol)
        _camelize_keys(json.loads(json.dumps(result, cls=NumpyEncoder)))

    once()
    samples: list[float] = []
    for _ in range(repeat):
        started = time.perf_counter()
        once()
        samples.append(time.perf_counter() - started)
    return statistics.median(samples) * MILLISECONDS


def load_groups(names: list[str] | None) -> dict[str, dict[str, Any]]:
    groups = {path.stem: json.loads(path.read_text()) for path in sorted(CASES_DIR.glob("*.json"))}
    groups = {name: cases for name, cases in groups.items() if cases}
    if names:
        groups = {name: cases for name, cases in groups.items() if name in names}
    combined: dict[str, Any] = {}
    for name, cases in groups.items():
        for key, spec in cases.items():
            combined[f"{name}_{key}"] = with_type(key, spec)
    groups[ALL_GROUPS] = combined
    return groups


def with_type(key: str, spec: Any) -> dict[str, Any]:
    """The spec with its type spelled out, so it keeps its meaning under another output key."""
    params: dict[str, Any] = dict(spec) if isinstance(spec, dict) else {}
    params.setdefault("type", key)
    return params


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=DEFAULT_REPEAT)
    parser.add_argument("--group", action="append", help="a fixtures/cases file stem")
    args = parser.parse_args()
    configure_logging("bench")
    binary = Path(os.environ.get("WICKS_BINARY", DEFAULT_BINARY))
    fixtures = sorted(BARS_DIR.glob(f"*{BENCH_FIXTURE_SUFFIX}.csv"))
    slower = 0
    for name, indicators in load_groups(args.group).items():
        for bars_path in fixtures:
            fields: dict[str, Any] = {"group": name, "fixture": bars_path.stem}
            try:
                blood_ms = time_blood(binary, bars_path, indicators, args.repeat)
            except CliError as err:
                logger.error("blood-wicks failed", exc_info=err, extra=fields)
                slower += 1
                continue
            python_ms = time_wickworks(bars_path, indicators, args.repeat)
            fields.update(
                {
                    "outputs": len(indicators),
                    "blood_ms": round(blood_ms, 2),
                    "wickworks_ms": round(python_ms, 2),
                    "speedup": round(python_ms / blood_ms, 1),
                }
            )
            if blood_ms >= python_ms:
                slower += 1
                logger.error("blood-wicks is not faster", extra=fields)
                continue
            logger.info("timed", extra=fields)
    logger.info("bench done", extra={"slower": slower})
    return 1 if slower else 0


if __name__ == "__main__":
    sys.exit(main())
