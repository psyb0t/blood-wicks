"""Time blood-wicks against the raw libraries wickworks calls underneath.

For every 5000-bar fixture and every indicator type that wickworks computes with one direct
library call (pandas-ta, smartmoneyconcepts, or a few lines of plain pandas and NumPy), it times
that call on a DataFrame built once and warmed once, so numba compilation and CSV parsing are
left out. No wickworks code runs: no request handling, no validation, no JSON encoding, and the
smartmoneyconcepts functions are the library's own, not wickworks' numba replacements.

blood-wicks is timed the same way, in-process, by the wicks-bench binary (bench/wicks_bench):
bars parsed once, one warm-up, then --repeat runs, median reported. It measures
- compute: the indicator routine alone, no JSON. Types whose routine wicks does not export
  (the multi-output types, previousHighLow, sessions) have none.
- compute_json: wicks.compute, so the request checks, the indicator and the whole response JSON.
- output: the registry dispatch writing that output's JSON value, without the request checks.
As secondary columns it also times the `wicks compute` binary as a fresh process, and a baseline
process request for the cheapest type, so the cost of process start can be read off.

fvg's compute is the fair value gap detection, the counterpart of smc.fvg; its compute_json runs
the shared analysis pass, as the fvg output does.

Types without a direct library call (supertrend, psar, liquidity, retracements and the analysis
outputs, which run wickworks' own code) are not timed. Cases where blood-wicks is slower in
process are logged as warnings; only a failed run exits 1.

Usage: python -m tests.bench_raw [--repeat N] [--indicator TYPE ...]
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pandas_ta as ta
from smartmoneyconcepts.smc import smc  # type: ignore[import-untyped]

from tests.bench import BENCH_FIXTURE_SUFFIX, DEFAULT_REPEAT, MILLISECONDS, time_blood
from tests.errors import CliError
from tests.logs import ROOT, configure_logging
from tests.parity import BARS_DIR, CLI_TIMEOUT_SECONDS, DEFAULT_BINARY, labels

logger = logging.getLogger(__name__)

BASELINE_TYPE = "mom"
DEFAULT_BENCH_BINARY = ROOT / ".build" / "wicks-bench"
NANOS_PER_MS = 1_000_000.0
BENCH_MEASUREMENTS = ("compute", "output", "response")
SLOWEST_SHOWN = 10
# Defaults wickworks v0.9.0 registry.py applies when a request gives no parameters.
BOLLINGER_DDOF = 0
PREVIOUS_PERIOD_FREQUENCY = "D"
SESSION = "London"


@dataclass(frozen=True)
class Frames:
    """The inputs each raw call reads, built once per fixture outside the timing."""

    df: pd.DataFrame
    by_time: pd.DataFrame
    ohlc: pd.DataFrame
    periods: pd.Series


def load_frames(bars_path: Path) -> Frames:
    df = pd.read_csv(bars_path, float_precision="round_trip")
    df["datetime"] = pd.to_datetime(df["time"], unit="s", utc=True)
    ohlc = df[["open", "high", "low", "close"]].copy()
    ohlc["volume"] = df["volume"].to_numpy()
    datetimes = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_localize(None)
    return Frames(
        df=df,
        by_time=df.set_index("datetime", drop=False),
        ohlc=ohlc,
        periods=datetimes.dt.to_period(PREVIOUS_PERIOD_FREQUENCY),
    )


def _hlc(f: Frames) -> tuple[pd.Series, pd.Series, pd.Series]:
    return f.df["high"], f.df["low"], f.df["close"]


def _cci(f: Frames) -> Any:
    tp = (f.df["high"] + f.df["low"] + f.df["close"]) / 3.0
    mean = tp.rolling(20).mean()
    mad = tp.rolling(20).apply(lambda x: np.fabs(x - x.mean()).mean(), raw=True)
    return (tp - mean) / (0.015 * mad)


def _kc(f: Frames) -> Any:
    middle = ta.ema(f.df["close"], length=20)
    band = ta.atr(*_hlc(f), length=10)
    return middle - 2.0 * band, middle, middle + 2.0 * band


def _squeeze(f: Frames) -> Any:
    out = ta.squeeze(*_hlc(f), bb_length=20, bb_std=2.0, kc_length=20, kc_scalar=1.5)
    bb = ta.bbands(f.df["close"], length=20, lower_std=2.0, upper_std=2.0, ddof=BOLLINGER_DDOF)
    kc = ta.kc(*_hlc(f), length=20, scalar=1.5, mamode="sma", tr=True)
    return out, bb, kc


def _previous_high_low(f: Frames) -> Any:
    df, periods = f.df, f.periods
    grouped = df.assign(_period=periods).groupby("_period", sort=True)
    previous_high = periods.map(grouped["high"].max().shift(1))
    previous_low = periods.map(grouped["low"].min().shift(1))
    broken_high = (df["high"] > previous_high).groupby(periods).cummax()
    broken_low = (df["low"] < previous_low).groupby(periods).cummax()
    return pd.DataFrame(
        {
            "PreviousHigh": previous_high,
            "PreviousLow": previous_low,
            "BrokenHigh": broken_high.astype(int),
            "BrokenLow": broken_low.astype(int),
        }
    )


def _moving_average(name: str, length: int) -> Callable[[Frames], Any]:
    def call(f: Frames) -> Any:
        return getattr(ta, name)(f.df["close"], length=length)

    return call


# Each output type and the call wickworks makes for it with default parameters.
RAW_CALLS: dict[str, Callable[[Frames], Any]] = {
    "rsi": lambda f: ta.rsi(f.df["close"], length=14),
    "ema": lambda f: ta.ema(f.df["close"], length=50),
    "sma": lambda f: ta.sma(f.df["close"], length=21),
    "atr": lambda f: ta.atr(*_hlc(f), length=14),
    "mfi": lambda f: ta.mfi(*_hlc(f), f.df["volume"], length=14),
    "vwap": lambda f: ta.vwap(
        f.by_time["high"], f.by_time["low"], f.by_time["close"], f.by_time["volume"], anchor="D"
    ),
    "macd": lambda f: ta.macd(f.df["close"], fast=12, slow=26, signal=9),
    "stoch": lambda f: ta.stoch(*_hlc(f), k=14, d=3, smooth_k=3),
    "adx": lambda f: ta.adx(*_hlc(f), length=14),
    "bbands": lambda f: ta.bbands(
        f.df["close"], length=20, lower_std=2.0, upper_std=2.0, ddof=BOLLINGER_DDOF
    ),
    "donchian": lambda f: ta.donchian(f.df["high"], f.df["low"], lower_length=20, upper_length=20),
    "willr": lambda f: ta.willr(*_hlc(f), length=14),
    "cci": _cci,
    "roc": lambda f: ta.roc(f.df["close"], length=10),
    "mom": lambda f: ta.mom(f.df["close"], length=10),
    "natr": lambda f: 100 * ta.atr(*_hlc(f), length=14) / f.df["close"],
    "uo": lambda f: ta.uo(*_hlc(f), fast=7, medium=14, slow=28),
    "obv": lambda f: ta.obv(f.df["close"], f.df["volume"]),
    "ad": lambda f: ta.ad(*_hlc(f), f.df["volume"]),
    "cmf": lambda f: ta.cmf(*_hlc(f), f.df["volume"], length=20),
    "adosc": lambda f: ta.adosc(*_hlc(f), f.df["volume"], fast=3, slow=10),
    "vwma": lambda f: ta.vwma(f.df["close"], f.df["volume"], length=10),
    "hma": _moving_average("hma", 21),
    "wma": _moving_average("wma", 21),
    "dema": _moving_average("dema", 21),
    "tema": _moving_average("tema", 21),
    "t3": _moving_average("t3", 10),
    "kama": _moving_average("kama", 10),
    "alma": _moving_average("alma", 10),
    "linreg": _moving_average("linreg", 14),
    "jma": _moving_average("jma", 7),
    "zlma": _moving_average("zlma", 10),
    "rma": _moving_average("rma", 10),
    "fwma": _moving_average("fwma", 10),
    "swma": _moving_average("swma", 10),
    "sinwma": _moving_average("sinwma", 14),
    "trima": _moving_average("trima", 10),
    "ichimoku": lambda f: ta.ichimoku(*_hlc(f), tenkan=9, kijun=26, senkou=52),
    "aroon": lambda f: ta.aroon(f.df["high"], f.df["low"], length=14),
    "kc": _kc,
    "vortex": lambda f: ta.vortex(*_hlc(f), length=14),
    "stochrsi": lambda f: ta.stochrsi(f.df["close"], length=14, rsi_length=14, k=3, d=3),
    "kvo": lambda f: ta.kvo(*_hlc(f), f.df["volume"], fast=34, slow=55, signal=13),
    "chandelierExit": lambda f: ta.chandelier_exit(
        *_hlc(f),
        high_length=22,
        low_length=22,
        atr_length=22,
        mult=2.0,  # type: ignore[arg-type]
    ),
    "fisher": lambda f: ta.fisher(f.df["high"], f.df["low"], length=9, signal=1),
    "trix": lambda f: ta.trix(f.df["close"], length=30, signal=9),
    "tsi": lambda f: ta.tsi(f.df["close"], fast=13, slow=25, signal=13),
    "squeeze": _squeeze,
    "previousHighLow": _previous_high_low,
    "sessions": lambda f: smc.sessions(f.by_time, session=SESSION),
    "fvg": lambda f: smc.fvg(f.ohlc, join_consecutive=False),
}


def time_raw(call: Callable[[Frames], Any], frames: Frames, repeat: int) -> float:
    call(frames)
    samples: list[float] = []
    for _ in range(repeat):
        started = time.perf_counter()
        call(frames)
        samples.append(time.perf_counter() - started)
    return statistics.median(samples) * MILLISECONDS


def time_in_process(binary: Path, bars_path: Path, kind: str, repeat: int) -> dict[str, Any]:
    """wicks-bench medians for one type in milliseconds; compute is None when it has none."""
    symbol, timeframe = labels(bars_path)
    command = [str(binary), str(bars_path), kind, str(repeat), symbol, timeframe]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=CLI_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise CliError(f"run {binary.name} for {kind} on {bars_path.name}") from err
    if done.returncode != 0:
        raise CliError(f"{binary.name} exited {done.returncode} for {kind}: {done.stderr.strip()}")
    try:
        report = json.loads(done.stdout)
    except json.JSONDecodeError as err:
        raise CliError(f"{binary.name} printed no JSON for {kind}") from err
    timings: dict[str, Any] = {}
    for name in BENCH_MEASUREMENTS:
        nanos = report[f"{name}_median_ns"]
        timings[name] = None if nanos is None else nanos / NANOS_PER_MS
    return timings


def ratio(raw_ms: float, blood_ms: float | None) -> float | None:
    if blood_ms is None or blood_ms <= 0:
        return None
    return round(raw_ms / blood_ms, 3)


def rounded(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def slower_reason(fields: dict[str, Any]) -> str | None:
    """Why blood-wicks is slower in process, or None when it is not."""
    compute = fields["speedup_compute"]
    if compute is not None and compute < 1:
        return "the indicator computation itself is slower than the raw call"
    if fields["speedup_compute_json"] >= 1:
        return None
    if compute is None:
        return "no compute-only routine to time; compute plus JSON is slower than the raw call"
    return "the computation is faster; writing the JSON response tips it over"


def geometric_mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(math.exp(statistics.fmean(math.log(v) for v in values)), 3)


def median_of(cases: list[dict[str, Any]], key: str, digits: int) -> float | None:
    values = [c[key] for c in cases if c[key] is not None]
    return round(statistics.median(values), digits) if values else None


def summarize(rows: list[dict[str, Any]]) -> None:
    by_type: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_type.setdefault(row["indicator"], []).append(row)
    slower_compute: list[str] = []
    for name, cases in by_type.items():
        speedup_compute = median_of(cases, "speedup_compute", 3)
        summary = {
            "indicator": name,
            "fixtures": len(cases),
            "raw_ms": median_of(cases, "raw_ms", 3),
            "blood_compute_ms": median_of(cases, "blood_compute_ms", 3),
            "blood_compute_json_ms": median_of(cases, "blood_compute_json_ms", 3),
            "speedup_compute": speedup_compute,
            "speedup_compute_json": median_of(cases, "speedup_compute_json", 3),
            "blood_output_ms": median_of(cases, "blood_output_ms", 3),
            "blood_process_ms": median_of(cases, "blood_process_ms", 2),
            "speedup_process": median_of(cases, "speedup_process", 3),
        }
        if speedup_compute is not None and speedup_compute < 1:
            slower_compute.append(name)
        logger.info("indicator median", extra=summary)
    for row in sorted(rows, key=lambda r: r["speedup_compute_json"])[:SLOWEST_SHOWN]:
        logger.info("slowest case", extra=row)
    with_compute = [r["speedup_compute"] for r in rows if r["speedup_compute"] is not None]
    logger.info(
        "bench-raw done",
        extra={
            "cases": len(rows),
            "slower_compute": sum(1 for v in with_compute if v < 1),
            "slower_compute_json": sum(1 for r in rows if r["speedup_compute_json"] < 1),
            "slower_process": sum(1 for r in rows if r["speedup_process"] < 1),
            "slower_compute_indicators": slower_compute,
            "geomean_speedup_compute": geometric_mean(with_compute),
            "geomean_speedup_compute_json": geometric_mean(
                [r["speedup_compute_json"] for r in rows]
            ),
            "geomean_speedup_process": geometric_mean([r["speedup_process"] for r in rows]),
        },
    )


@dataclass(frozen=True)
class Binaries:
    """The process binary (`wicks`) and the in-process benchmark binary (`wicks-bench`)."""

    process: Path
    in_process: Path


def time_case(
    binaries: Binaries,
    bars_path: Path,
    frames: Frames,
    name: str,
    repeat: int,
) -> dict[str, Any]:
    raw_ms = time_raw(RAW_CALLS[name], frames, repeat)
    blood = time_in_process(binaries.in_process, bars_path, name, repeat)
    process_ms = time_blood(binaries.process, bars_path, {name: True}, repeat)
    return {
        "indicator": name,
        "fixture": bars_path.stem,
        "raw_ms": round(raw_ms, 3),
        "blood_compute_ms": rounded(blood["compute"], 3),
        "blood_compute_json_ms": rounded(blood["response"], 3),
        "speedup_compute": ratio(raw_ms, blood["compute"]),
        "speedup_compute_json": ratio(raw_ms, blood["response"]),
        "blood_output_ms": rounded(blood["output"], 3),
        "blood_process_ms": round(process_ms, 2),
        "speedup_process": ratio(raw_ms, process_ms),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=DEFAULT_REPEAT)
    parser.add_argument("--indicator", action="append", help="an output type, as in RAW_CALLS")
    args = parser.parse_args()
    configure_logging("bench_raw")
    binaries = Binaries(
        process=Path(os.environ.get("WICKS_BINARY", DEFAULT_BINARY)),
        in_process=Path(os.environ.get("WICKS_BENCH_BINARY", DEFAULT_BENCH_BINARY)),
    )
    names = args.indicator or list(RAW_CALLS)
    unknown = [name for name in names if name not in RAW_CALLS]
    if unknown:
        logger.error("no raw call for these types", extra={"types": unknown})
        return 1
    fixtures = sorted(BARS_DIR.glob(f"*{BENCH_FIXTURE_SUFFIX}.csv"))
    rows: list[dict[str, Any]] = []
    failed = 0
    for bars_path in fixtures:
        frames = load_frames(bars_path)
        try:
            baseline_ms = time_blood(
                binaries.process, bars_path, {BASELINE_TYPE: True}, args.repeat
            )
        except CliError as err:
            logger.error("process baseline failed", exc_info=err, extra={"fixture": bars_path.stem})
            failed += 1
            continue
        logger.info(
            "process baseline",
            extra={
                "fixture": bars_path.stem,
                "indicator": BASELINE_TYPE,
                "blood_process_ms": round(baseline_ms, 2),
            },
        )
        for name in names:
            case = {"indicator": name, "fixture": bars_path.stem}
            try:
                fields = time_case(binaries, bars_path, frames, name, args.repeat)
            except CliError as err:
                logger.error("blood-wicks failed", exc_info=err, extra=case)
                failed += 1
                continue
            except Exception as err:  # intentional: any library failure is reported, not fatal
                logger.error("raw call failed", exc_info=err, extra=case)
                failed += 1
                continue
            fields["blood_process_baseline_ms"] = round(baseline_ms, 2)
            rows.append(fields)
            reason = slower_reason(fields)
            if reason is not None:
                logger.warning("blood-wicks is slower", extra={**fields, "reason": reason})
                continue
            logger.info("timed", extra=fields)
    summarize(rows)
    if failed:
        logger.error("bench-raw had failures", extra={"failed": failed})
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
