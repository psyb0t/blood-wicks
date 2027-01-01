# Blood code

Applies to `wicks/` and `cli/`.

- **BLD1** The `wicks` package keeps `caps: []`. Files, network, clock and environment access belong in `cli/`.
- **BLD2** All files of a package share one namespace, so private helpers and constants carry an area prefix: `an_`/`AN_` analysis, `ma_`/`MA_` averages, `ser_`/`SER_` series, `mo_`/`MO_` multi-output, `ev_`/`EV_` events, `val_`/`VAL_` validation, `serve_` the server.
- **BLD3** Numbers and strings with a meaning are named `const`s.
- **BLD4** `///` doc comments start with the symbol's name and say what it computes, including which wickworks, pandas-ta, pandas or NumPy routine it reproduces.
- **BLD5** `blood check` and `blood lint` (`make lint`) pass with no warnings left behind.
