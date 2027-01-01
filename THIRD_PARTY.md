# Third-party attribution

blood-wicks is WTFPL (see [LICENSE](LICENSE)). It is a port of [wickworks](https://github.com/psyb0t/docker-wickworks), which is WTFPL too. The table lists third-party code and data that is ported into this repository or compiled into the `wicks` binary, and therefore ships under its own license alongside blood-wicks' own.

| Component | Kind | SPDX license | Source URL | Location | License text |
|---|---|---|---|---|---|
| pandas-ta | ported source | MIT | https://github.com/twopirllc/pandas-ta | indicator math in `wicks/src/series*.blood`, `wicks/src/averages*.blood`, `wicks/src/momentum.blood`, `wicks/src/multi*.blood`, `wicks/src/window.blood` and `wicks/src/analysis*.blood` | [LICENSES/pandas-ta-MIT.txt](LICENSES/pandas-ta-MIT.txt) |
| smartmoneyconcepts, through wickworks' port and point-in-time rewrite | ported source (modified) | MIT | https://github.com/joshyattridge/smart-money-concepts | swing, order block, fair value gap, BOS/CHoCH, liquidity, retracement, session and previous high/low rules in `wicks/src/events*.blood` and `wicks/src/analysis*.blood` | [LICENSES/smartmoneyconcepts-MIT.txt](LICENSES/smartmoneyconcepts-MIT.txt) |
| pandas | ported algorithms | BSD-3-Clause | https://github.com/pandas-dev/pandas | rolling sum, rolling variance and exponentially weighted mean routines in `wicks/src/` | [LICENSES/pandas-BSD-3-Clause.txt](LICENSES/pandas-BSD-3-Clause.txt) |
| NumPy | ported algorithms | BSD-3-Clause | https://github.com/numpy/numpy | pairwise summation and rounding in `wicks/src/` | [LICENSES/numpy-BSD-3-Clause.txt](LICENSES/numpy-BSD-3-Clause.txt) |
| Unicode character data | generated data | Unicode-3.0 | https://www.unicode.org/ | `wicks/src/validation_unicode.blood` | [LICENSES/unicode-LICENSE.txt](LICENSES/unicode-LICENSE.txt) |
| Blood standard library and the `http`, `mcp`, `jsonrpc`, `tls`, `schedule` and `html` packages | compiled into the binary | MIT | https://github.com/anomalyco/blood | the `wicks` binary | [LICENSES/blood-MIT.txt](LICENSES/blood-MIT.txt) |
| blood-aichteeteapee (`aichteeteapee`, `aichteeteapee.serbewr` and `aichteeteapee.emseepee`) | compiled into the binary | MIT | https://github.com/psyb0t/blood-aichteeteapee | the `wicks` binary | [LICENSES/blood-aichteeteapee-MIT.txt](LICENSES/blood-aichteeteapee-MIT.txt) |
| blood-ctxerrors | compiled into the binary | MIT | https://github.com/psyb0t/blood-ctxerrors | the `wicks` binary | [LICENSES/blood-ctxerrors-MIT.txt](LICENSES/blood-ctxerrors-MIT.txt) |

The Blood standard library incorporates further third-party works. Their notices are in [Blood's THIRD-PARTY-NOTICES.md](https://github.com/anomalyco/blood/blob/main/THIRD-PARTY-NOTICES.md).

The container image is built on a distroless Debian base image, which carries the licenses of its own packages.
