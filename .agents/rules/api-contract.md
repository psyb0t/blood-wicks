# API contract

Applies to `wicks/src/` and `cli/`.

- **API1** wickworks v0.9.0 defines the behaviour: indicator names, parameters, defaults, response fields, status codes and error messages. A change that differs from it needs a row in `docs/compatibility.md`.
- **API2** Error messages for unknown types, bad parameters and missing bars are copied from wickworks byte for byte. `tests/errors_parity.py` compares them.
- **API3** The response holds `symbol`, `timeframe`, `candles` and exactly the requested outputs, in request order, with camelCase keys. `NaN` and infinity are written as `null`.
- **API4** wickworks quirks are ported, not fixed: `crashes.blood` for its 500 cases, `chandelierExit` ignoring `multiplier`, `trix` swapping `length` and `signal`.
- **API5** A new or changed indicator touches `registry.blood`, `validation.blood`, `requirements.blood`, the parity cases, `docs/indicators.md` or `docs/smc.md`, and the skill's indicator list.
- **API6** `POST /` checks in this order: content type and body (422), bar count (413), empty `bars` or `indicators` (400), then the indicators.
