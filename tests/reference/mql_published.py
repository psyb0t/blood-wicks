"""Indicators computed from their published definitions, where pandas-ta 0.4.71b0 differs.

Wilder's average, RSI and ADX (J. Welles Wilder, New Concepts in Technical Trading Systems,
1978): the first average is the simple average of the first length values, and each later one
is (previous * (length - 1) + value) / length. pandas-ta starts RSI, ADX's directional
movement and rma at the first value instead, which moves the first hundred or so bars.
https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/relative-strength-index-rsi
https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/average-directional-index-adx

Parabolic SAR (Wilder, the same book): the stop for the next bar is never moved into the range
of the last two bars, and price reverses the position when it passes that stop. The limit comes
before the reversal check, as in TA-Lib and MetaTrader; TradingView's ta.sar checks the
unlimited value first.
https://ta-lib.org/functions/sar

Stochastic and Stochastic RSI: (value - lowest) / (highest - lowest). A window with no range is
0 / 0 and has no value; pandas-ta reports 0, which reads as oversold.
https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/stochastic-oscillator-fast-slow-and-full

DEMA and TEMA (Patrick Mulloy, Technical Analysis of Stocks & Commodities, 1994): 2 * E1 - E2
and 3 * E1 - 3 * E2 + E3, each E an exponential average of the one before. Each average starts
with the simple average of its first length values, as TA-Lib and TradingView's ta.ema do;
pandas-ta starts the second and third from a single value.
https://ta-lib.org/functions/dema

Volume-weighted deviation: the square root of the volume-weighted mean of (price - VWAP)^2, all
of it around the VWAP of the bar it is read on. pandas-ta keeps each bar's own VWAP in the sum,
which makes the bands narrower. The running form is D. H. D. West's (Communications of the ACM
22(9), 1979), which does not subtract two large sums.

`test_published_indicators.py` checks these against PyneCore (TradingView's logic), and against
values TA-Lib and Wolfram gave for the same real candles.
"""

import math

import numpy as np

FULL_SCALE = 100.0
# An RSI that moves by less than this over a window is constant up to rounding.
RSI_FLAT_RANGE = 1e-10
SAR_TOLERANCE = 1e-10
# Two price moves closer than this share of the price are equal: the rest is rounding.
MOVE_ROUNDING = 4 * np.finfo(float).eps
TWO_BARS_BACK = 2
DEMA_STAGES = 2
TEMA_STAGES = 3


def wilder_average(values: np.ndarray, length: int) -> np.ndarray:
    """Wilder's average, NaN until length values were seen. A missing value gives no value on
    its bar and leaves the average as it was."""
    averages = np.full(len(values), math.nan)
    total = 0.0
    seen = 0
    average = math.nan
    for bar, value in enumerate(values):
        if not math.isfinite(value):
            continue
        seen += 1
        if seen <= length:
            total += value
            average = total / length
        else:
            average = (average * (length - 1) + value) / length
        if seen >= length:
            averages[bar] = average
    return averages


def exponential_average(values: np.ndarray, length: int) -> np.ndarray:
    """The exponential average with weight 2 / (length + 1), from the simple average of the
    first length values on. Leading missing values are skipped."""
    averages = np.full(len(values), math.nan)
    present = np.flatnonzero(np.isfinite(values))
    if len(present) < length:
        return averages
    first = present[0] + length - 1
    weight = 2.0 / (length + 1)
    average = float(np.mean(values[present[0] : first + 1]))
    averages[first] = average
    for bar in range(first + 1, len(values)):
        average += weight * (values[bar] - average)
        averages[bar] = average
    return averages


def multiple_exponential_average(values: np.ndarray, length: int, stages: int) -> np.ndarray:
    """Mulloy's DEMA (2 stages) or TEMA (3 stages)."""
    first = exponential_average(values, length)
    second = exponential_average(first, length)
    if stages == DEMA_STAGES:
        return 2 * first - second
    return 3 * first - 3 * second + exponential_average(second, length)


def relative_strength_index(close: np.ndarray, length: int) -> np.ndarray:
    """Wilder's RSI, first on bar length. No value while there was no movement at all."""
    change = np.diff(close, prepend=math.nan)
    gain = wilder_average(np.where(np.isnan(change), math.nan, np.maximum(change, 0.0)), length)
    loss = wilder_average(np.where(np.isnan(change), math.nan, np.maximum(-change, 0.0)), length)
    total = gain + loss
    index = np.full(len(close), math.nan)
    has_moved = total > 0
    index[has_moved] = FULL_SCALE * (gain[has_moved] / total[has_moved])
    return index


def directional_movement(
    high: np.ndarray, low: np.ndarray, true_range: np.ndarray, length: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """ADX, +DI and -DI. The first bar has no previous bar, so it takes no part. A bar whose
    high and low moved out by the same amount has no direction."""
    up = np.diff(high, prepend=math.nan)
    down = -np.diff(low, prepend=math.nan)
    is_missing = np.isnan(up)
    rounding = MOVE_ROUNDING * np.abs(high)
    plus = np.where((up - down > rounding) & (up > rounding), up, 0.0)
    minus = np.where((down - up > rounding) & (down > rounding), down, 0.0)
    ranges = np.where(is_missing, math.nan, true_range)
    average_range = wilder_average(ranges, length)
    with np.errstate(divide="ignore", invalid="ignore"):
        plus_index = (
            FULL_SCALE
            * wilder_average(np.where(is_missing, math.nan, plus), length)
            / average_range
        )
        minus_index = (
            FULL_SCALE
            * wilder_average(np.where(is_missing, math.nan, minus), length)
            / average_range
        )
        total = plus_index + minus_index
        movement = FULL_SCALE * (np.abs(plus_index - minus_index) / total)
    movement = np.where(total == 0, 0.0, movement)
    return wilder_average(movement, length), plus_index, minus_index


def window_position(
    value: np.ndarray, high: np.ndarray, low: np.ndarray, length: int, flat_range: float = 0.0
) -> np.ndarray:
    """Where value sits between the lowest low and highest high of length bars, 0 to 100. No
    value for a window with a missing bar or a range of at most flat_range."""
    position = np.full(len(value), math.nan)
    for bar in range(length - 1, len(value)):
        window = slice(bar - length + 1, bar + 1)
        lowest = np.min(low[window])
        spread = np.max(high[window]) - lowest
        if math.isfinite(spread) and spread > flat_range:
            # The ratio first, so a value at the top is 100 and not 99.99999999999999.
            position[bar] = FULL_SCALE * ((value[bar] - lowest) / spread)
    return position


def simple_average(values: np.ndarray, length: int) -> np.ndarray:
    """The mean of length values, NaN while one of them is missing."""
    averages = np.full(len(values), math.nan)
    for bar in range(length - 1, len(values)):
        window = values[bar - length + 1 : bar + 1]
        if np.isfinite(window).all():
            averages[bar] = math.fsum(window) / length
    return averages


def volume_weighted_deviation(
    price: np.ndarray, volume: np.ndarray, period: np.ndarray
) -> np.ndarray:
    """The volume-weighted standard deviation of price since its period began. period is any
    label that changes when a new period starts. NaN while the period has no volume."""
    deviation = np.full(len(price), math.nan)
    total = mean = squares = 0.0
    for bar in range(len(price)):
        if bar == 0 or period[bar] != period[bar - 1]:
            total = mean = squares = 0.0
        total += volume[bar]
        if total <= 0:
            continue
        if total == volume[bar]:
            mean = price[bar]
        offset = price[bar] - mean
        mean += offset * volume[bar] / total
        squares += volume[bar] * offset * (price[bar] - mean)
        deviation[bar] = math.sqrt(max(squares, 0.0) / total)
    return deviation


def parabolic_sar(
    high: np.ndarray, low: np.ndarray, close: np.ndarray, step: float, maximum: float
) -> tuple[np.ndarray, np.ndarray]:
    """Wilder's SAR below price (long) and above it (short), the other NaN on each bar and both
    NaN on bar 0. Bar 1 starts long when it closed above bar 0. A price equal to the stop does
    not reverse."""
    size = len(close)
    below = np.full(size, math.nan)
    above = np.full(size, math.nan)
    if size < TWO_BARS_BACK:
        return below, above
    is_long = close[1] - close[0] > SAR_TOLERANCE
    extreme = high[1] if is_long else low[1]
    stop = low[0] if is_long else high[0]
    factor = step
    for bar in range(1, size):
        stop += factor * (extreme - stop)
        recent = slice(max(bar - TWO_BARS_BACK, 0), bar)
        stop = min(stop, low[recent].min()) if is_long else max(stop, high[recent].max())
        if is_long and stop - low[bar] > SAR_TOLERANCE:
            is_long = False
            stop = max(extreme, high[bar - 1], high[bar])
            extreme, factor = low[bar], step
        elif not is_long and high[bar] - stop > SAR_TOLERANCE:
            is_long = True
            stop = min(extreme, low[bar - 1], low[bar])
            extreme, factor = high[bar], step
        elif is_long and high[bar] - extreme > SAR_TOLERANCE:
            extreme, factor = high[bar], min(factor + step, maximum)
        elif not is_long and extreme - low[bar] > SAR_TOLERANCE:
            extreme, factor = low[bar], min(factor + step, maximum)
        (below if is_long else above)[bar] = stop
    return below, above
