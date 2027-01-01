"""Fetch real bars from a market-data service into fixtures/bars/*.csv.

The parity and benchmark checks read these files. They are committed, so a test run needs no
network. `make fixtures-fetch` refreshes them; MARKET_DATA_URL picks the service.
"""

from __future__ import annotations

import csv
import logging
import os
import sys
from dataclasses import dataclass

import requests

from tests.errors import FetchError
from tests.logs import ROOT, configure_logging

logger = logging.getLogger(__name__)

OUTPUT_DIR = ROOT / "fixtures" / "bars"
ENV_URL = "MARKET_DATA_URL"
EXIT_NOT_CONFIGURED = 2
TIMEOUT_SECONDS = 60
PAGE_LIMIT = 10_000
HEADER = ("time", "open", "high", "low", "close", "volume")
# The end of the window, fixed so a refresh fetches the same bars.
WINDOW_END = 1_798_000_000
# Markets close at night and at weekends, so ask for this many times the span and keep the tail.
SPAN_FACTOR = 3
TIMEFRAME_SECONDS = {"M1": 60, "M5": 300, "H1": 3600, "D1": 86_400}


@dataclass(frozen=True)
class Series:
    name: str
    broker: str
    symbol: str
    timeframe: str
    count: int


SERIES = (
    Series("eurusd_h1_5000", "roboforex-pro", "EURUSD", "H1", 5000),
    Series("btcusd_h1_5000", "roboforex-pro", "BTCUSD", "H1", 5000),
    Series("us500_m5_5000", "roboforex-pro", "US500", "M5", 5000),
    Series("xauusd_d1_2000", "roboforex-pro", "XAUUSD", "D1", 2000),
    Series("btcusdt_m1_5000", "binance", "BTCUSDT", "M1", 5000),
)


def fetch(base_url: str, series: Series) -> list[dict[str, float]]:
    """The last `series.count` bars that opened before WINDOW_END."""
    step = TIMEFRAME_SECONDS[series.timeframe]
    start = WINDOW_END - SPAN_FACTOR * series.count * step
    url = f"{base_url}/v1/brokers/{series.broker}/symbols/{series.symbol}/bars"
    bars: list[dict[str, float]] = []
    cursor: str | None = None
    while True:
        params: dict[str, str | int] = {
            "timeframe": series.timeframe,
            "from": start,
            "to": WINDOW_END,
            "limit": PAGE_LIMIT,
        }
        if cursor:
            params["cursor"] = cursor
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT_SECONDS)
            response.raise_for_status()
        except requests.RequestException as err:
            raise FetchError(f"fetch {series.name}") from err
        body = response.json()
        bars.extend(body["bars"])
        logger.debug(
            "page fetched",
            extra={"series": series.name, "returned": len(body["bars"]), "total": len(bars)},
        )
        cursor = body.get("nextCursor")
        if not cursor:
            break
    if len(bars) < series.count:
        raise FetchError(f"{series.name}: got {len(bars)} bars, need {series.count}")
    return bars[-series.count :]


def write_csv(series: Series, bars: list[dict[str, float]]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{series.name}.csv"
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        for bar in bars:
            volume = bar.get("realVolume") or bar.get("tickVolume") or 0
            row = (bar["time"], bar["open"], bar["high"], bar["low"], bar["close"], volume)
            writer.writerow(row)
    logger.info(
        "fixture written",
        extra={"series": series.name, "bars": len(bars), "path": str(path.relative_to(ROOT))},
    )


def main() -> int:
    configure_logging("fetch_fixtures")
    base_url = os.environ.get(ENV_URL, "").rstrip("/")
    if not base_url:
        logger.error("market-data service not set", extra={"env": ENV_URL})
        return EXIT_NOT_CONFIGURED
    for series in SERIES:
        try:
            bars = fetch(base_url, series)
        except FetchError as err:
            logger.error("fixture fetch failed", exc_info=err, extra={"series": series.name})
            return 1
        write_csv(series, bars)
    return 0


if __name__ == "__main__":
    sys.exit(main())
