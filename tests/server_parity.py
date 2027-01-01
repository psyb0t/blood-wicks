"""Check `wicks serve` against wickworks' HTTP service: REST, MCP, status codes and bodies.

The built binary runs on a free port and wickworks runs in process. Each case sends the same
request to both and compares the answers: numbers within tests.parity's tolerance, everything
else exactly, Pydantic's 422 bodies and MCP error texts included. Where the two differ on
purpose (the API version, the order of a page route's Allow header) the case says which part it
compares.

With --bench the script also measures requests per second of POST / with 5000 bars and
rsi, macd and ema, against wickworks under uvicorn with the same number of workers.

Usage: python -m tests.server_parity [--fixture NAME ...] [--show N] [--bench]
"""

from __future__ import annotations

import argparse
import contextlib
import http.client
import json
import logging
import multiprocessing
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from tests.errors import CliError, VerificationError
from tests.logs import LOG_DIR, ROOT, configure_logging
from tests.parity import BARS_DIR, DEFAULT_BINARY, Differences, compare, labels

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"
MAX_BARS = 5000
WORKERS = 2
START_TIMEOUT_SECONDS = 30.0
STOP_TIMEOUT_SECONDS = 15.0
REQUEST_TIMEOUT_SECONDS = 120.0
HEALTH_POLL_SECONDS = 0.05
DEFAULT_SHOWN_DIFFERENCES = 5
OVERSIZED_BODY_BYTES = 8_000_000
BENCH_FIXTURE = "btcusdt_m1_5000"
BENCH_SECONDS = 15.0
BENCH_WARMUP_SECONDS = 5.0
BENCH_CLIENTS = (1, 4)
BENCH_INDICATORS: dict[str, Any] = {"rsi": True, "macd": True, "ema": True}

JSON_TYPE = "application/json"
EVENT_STREAM_TYPE = "text/event-stream"
JSON_HEADERS = {"content-type": JSON_TYPE}
MCP_HEADERS = {"content-type": JSON_TYPE, "accept": f"{JSON_TYPE}, {EVENT_STREAM_TYPE}"}
# How long the GET /mcp stream must stay open without sending anything.
STREAM_QUIET_SECONDS = 1.5
# Nesting depths on either side of the two limits wickworks under uvicorn on Python 3.12 has:
# its 422 echo fails to encode past about 969 levels, its JSON reader past about 9982.
ECHO_NESTING = 900
TOO_DEEP_ECHO_NESTING = 1100
DECODER_NESTING = 9000
TOO_DEEP_DECODER_NESTING = 12000
# Bar times pandas cannot turn into timestamps: past the timestamp range, at the int64 limit, and
# past the uint64 limit. From 2^63 up to the uint64 limit pandas wraps times into negative int64s
# instead, a documented difference, so no case sits there.
OUT_OF_RANGE_TIME = 10**15
INT64_MAX_TIME = 2**63 - 1
HUGE_TIME = 10**20
# More digits than Python's int parser accepts by default (4300).
LONG_INT_DIGITS = 5000
UTF8_BOM = b"\xef\xbb\xbf"

INDICATOR_SETS: dict[str, dict[str, Any]] = {
    "basic": BENCH_INDICATORS,
    "params": {
        "rsi_5": {"type": "rsi", "length": 5},
        "ema_200": {"type": "ema", "length": 200},
        "slow_macd": {"type": "macd", "fast": 8, "slow": 21, "signal": 5},
        "atr": True,
        "bbands": True,
    },
    "structures": {"order_blocks": True, "fvg": True, "levels": True, "momentum": True},
}


@dataclass(frozen=True)
class Answer:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError as err:
            raise VerificationError(
                f"not JSON (status {self.status}): {self.body[:200]!r}"
            ) from err


Send = Callable[[str, str, dict[str, str], bytes], Answer]
# A view picks the part of an answer the two servers must agree on.
View = Callable[[Answer], Any]


@dataclass(frozen=True)
class Case:
    name: str
    method: str
    path: str
    view: View
    headers: dict[str, str]
    body: bytes = b""


def encode(value: Any) -> bytes:
    return json.dumps(value).encode()


def whole(answer: Answer) -> Any:
    is_json = answer.headers.get("content-type", "").startswith(JSON_TYPE)
    if is_json and answer.body:
        return {"status": answer.status, "body": answer.json()}
    return {"status": answer.status, "text": answer.body.decode()}


def status_only(answer: Answer) -> Any:
    return {"status": answer.status}


def with_allow(answer: Answer) -> Any:
    # HEAD answers carry no body over a socket, while the in-process client keeps it.
    return {"status": answer.status, "allow": answer.headers.get("allow")}


def method_not_allowed(answer: Answer) -> Any:
    return {**whole(answer), "allow": answer.headers.get("allow")}


def redirect(answer: Answer) -> Any:
    location = answer.headers.get("location", "")
    return {"status": answer.status, "path": location.split("testserver")[-1]}


def rpc_error_code(answer: Answer) -> Any:
    return {"status": answer.status, "code": answer.json()["error"]["code"]}


def initialize_result(answer: Answer) -> Any:
    return {"status": answer.status, "body": answer.json()}


def page(answer: Answer) -> Any:
    """A page answer: status, content type and body bytes."""
    return {
        "status": answer.status,
        "content_type": answer.headers.get("content-type"),
        "text": answer.body.decode(),
    }


def openapi_document(answer: Answer) -> Any:
    """The OpenAPI document without its API version, which follows each server's own."""
    document = answer.json()
    document["info"].pop("version")
    return {"status": answer.status, "body": document}


def page_method_not_allowed(answer: Answer) -> Any:
    """Starlette writes the Allow header of a page route from a set, in no fixed order."""
    allowed = sorted(method.strip() for method in answer.headers.get("allow", "").split(","))
    return {**whole(answer), "allow": allowed}


def health_result(answer: Answer) -> Any:
    result = answer.json()["result"]
    structured = result["structuredContent"]
    text = json.loads(result["content"][0]["text"])
    structured.pop("version")
    text.pop("version")
    return {
        "status": answer.status,
        "structured": structured,
        "text": text,
        "is_error": result["isError"],
    }


def tool_result(answer: Answer) -> Any:
    """A tools/call answer with its text block parsed when it holds JSON."""
    body = answer.json()
    for block in body["result"]["content"]:
        with contextlib.suppress(ValueError):
            block["text"] = json.loads(block["text"])
    return {"status": answer.status, "body": body}


def rest(name: str, payload: Any, view: View = whole) -> Case:
    body = payload if isinstance(payload, bytes) else encode(payload)
    return Case(name, "POST", "/", view, JSON_HEADERS, body)


def rpc(
    name: str,
    method: str,
    params: Any = None,
    view: View = whole,
    path: str = "/mcp",
) -> Case:
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": 7, "method": method}
    if params is not None:
        message["params"] = params
    return Case(name, "POST", path, view, MCP_HEADERS, encode(message))


def call(name: str, tool: str, arguments: Any = None, view: View = tool_result) -> Case:
    params: dict[str, Any] = {"name": tool}
    if arguments is not None:
        params["arguments"] = arguments
    return rpc(name, "tools/call", params, view)


def read_bars(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = pd.read_csv(path).to_dict(orient="records")
    return records


def request_body(path: Path, bars: list[dict[str, Any]], indicators: dict[str, Any]) -> Any:
    symbol, timeframe = labels(path)
    return {"symbol": symbol, "timeframe": timeframe, "bars": bars, "indicators": indicators}


def one_bar_more(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [*bars, {**bars[-1], "time": bars[-1]["time"] + 60}]


def last_time(bars: list[dict[str, Any]], time: int) -> list[dict[str, Any]]:
    """The bars with the last one's time replaced."""
    return [*bars[:-1], {**bars[-1], "time": time}]


def compute_cases(path: Path) -> list[Case]:
    bars = read_bars(path)
    cases = []
    for set_name, indicators in INDICATOR_SETS.items():
        payload = request_body(path, bars, indicators)
        cases.append(rest(f"{path.stem} rest {set_name}", payload))
        cases.append(call(f"{path.stem} mcp {set_name}", "compute", payload))
    return cases


def rest_cases(bars: list[dict[str, Any]]) -> list[Case]:
    few = bars[:60]
    first = bars[0]
    too_many = one_bar_more(bars)
    rsi = {"rsi": True}

    def specs(indicators: Any, series: list[dict[str, Any]] = few) -> Any:
        return {"bars": series, "indicators": indicators}

    valid = encode(specs(rsi))
    nan_time = encode(specs(rsi, [{**first, "time": float("nan")}]))
    schema_failures: dict[str, Any] = {
        "bad json": b"{",
        "trailing comma": b'{"a":1,}',
        "extra data": b"{} x",
        "bad escape": b'{"a":"\\x"}',
        "control character": b'{"a":"\x01"}',
        "byte order mark": UTF8_BOM + valid,
        "lone surrogate": b'{"symbol":"\\ud800"}',
        "invalid utf-8": b'{"symbol":"\xff"}',
        "nan time echoed": nan_time,
        "infinite price": encode(specs(rsi, [{**first, "open": float("inf")}])),
        "long int literal": b'{"bars":[{"time":' + b"9" * LONG_INT_DIGITS + b"}]}",
        "nested echo": b"[" * ECHO_NESTING + b"]" * ECHO_NESTING,
        "too deep echo": b"[" * TOO_DEEP_ECHO_NESTING + b"]" * TOO_DEEP_ECHO_NESTING,
        "nested decode": b"[" * DECODER_NESTING,
        "too deep decode": b"[" * TOO_DEEP_DECODER_NESTING,
        "out of range time": specs(rsi, last_time(few, OUT_OF_RANGE_TIME)),
        "int64 max time": specs(rsi, last_time(few, INT64_MAX_TIME)),
        "huge time": specs(rsi, last_time(few, HUGE_TIME)),
        "float time": specs(rsi, [{**first, "time": float(first["time"]) + 0.5}]),
        "null body": b"null",
        "empty body": b"",
        "array body": [1],
        "missing bars": {"indicators": rsi},
        "extra field": {**specs(rsi), "extra": 1},
        "extra bar field": specs(rsi, [{**first, "tick": 1}]),
        "high below low": specs(rsi, [{**first, "high": first["low"] - 1}]),
        "repeated time": specs(rsi, [first, first]),
        "string price": specs(rsi, [{**first, "open": "x"}]),
        "long symbol": {**specs(rsi), "symbol": "s" * 129},
        "spec false": specs({"rsi": False}),
        "spec number": specs({"rsi": 1}),
        "indicators array": specs([]),
    }
    exact: dict[str, Any] = {
        "empty bars": specs(rsi, []),
        "empty indicators": specs({}),
        "no indicators": {"bars": few},
        "empty bars and indicators": specs({}, []),
        "too many bars": specs(rsi, too_many),
        "too many bars no indicators": specs({}, too_many),
        "unknown type": specs({"nope": True}),
        "unknown override": specs({"out": {"type": "nope"}}),
        "type not a string": specs({"out": {"type": 5}}),
        "unknown parameter": specs({"rsi": {"zz": 1}}),
        "parameter not an int": specs({"rsi": {"length": "a"}}),
        "parameter not positive": specs({"rsi": {"length": 0}}),
        "fast not below slow": specs({"macd": {"fast": 30, "slow": 20}}),
        "insufficient bars": specs({"rsi": {"length": 30}, "slow": {"type": "ema"}}, bars[:20]),
        "insufficient smc": specs({"order_blocks": True, "macd": True}, bars[:10]),
        "indicator code raises": specs({"sma": {"length": 1}}),
        "validation raises": specs({"vwap": {"sessionOffset": "5\u017f"}}),
    }
    cases = [rest(f"body {name}", payload) for name, payload in schema_failures.items()]
    cases += [rest(name, payload) for name, payload in exact.items()]
    cases += [
        Case("text/plain", "POST", "/", whole, {"content-type": "text/plain"}, b"{}"),
        Case("text/plain valid body", "POST", "/", whole, {"content-type": "text/plain"}, valid),
        Case("json suffix type", "POST", "/", whole, {"content-type": "application/x+json"}, valid),
        Case("no content type", "POST", "/", whole, {}, valid),
        Case(
            "charset content type",
            "POST",
            "/",
            whole,
            {"content-type": f"{JSON_TYPE}; charset=utf-8"},
            encode(specs({})),
        ),
    ]
    return cases


def routing_cases() -> list[Case]:
    routes: list[tuple[str, str, View]] = [
        ("GET", "/", method_not_allowed),
        ("POST", "/health", method_not_allowed),
        ("DELETE", "/metadata", method_not_allowed),
        ("HEAD", "/health", with_allow),
        ("OPTIONS", "/health", method_not_allowed),
        ("GET", "/nope", whole),
        ("GET", "/health/", redirect),
        ("GET", "/metadata/?a=1", redirect),
        ("GET", "/mcp/x", whole),
        ("GET", "/health?x=1", status_only),
        ("GET", "/docs", page),
        ("GET", "/redoc", page),
        ("GET", "/docs/oauth2-redirect", page),
        ("GET", "/openapi.json", openapi_document),
        ("HEAD", "/docs", status_only),
        ("POST", "/docs", page_method_not_allowed),
        ("DELETE", "/openapi.json", page_method_not_allowed),
        ("GET", "/docs/", redirect),
        ("GET", "/redoc/", redirect),
    ]
    return [Case(f"{method} {path}", method, path, view, {}) for method, path, view in routes]


def mcp_protocol_cases() -> list[Case]:
    client = {"name": "parity", "version": "1"}

    def hello(version: Any) -> dict[str, Any]:
        return {"protocolVersion": version, "capabilities": {}, "clientInfo": client}

    cases = [
        rpc(f"initialize {version}", "initialize", hello(version), initialize_result)
        for version in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2099-01-01", 5)
    ]
    cases += [
        rpc("initialize without params", "initialize", {}),
        rpc("initialize on /mcp/", "initialize", hello("2025-06-18"), initialize_result, "/mcp/"),
        rpc("ping", "ping"),
        rpc("tools/list", "tools/list"),
        rpc("tools/list with cursor", "tools/list", {"cursor": "abc"}),
        rpc("resources/list", "resources/list"),
        rpc("resources/templates/list", "resources/templates/list"),
        rpc("prompts/list", "prompts/list"),
        rpc("resources/read", "resources/read", {"uri": "file:///x"}),
        rpc("resources/read no uri", "resources/read", {}),
        rpc("prompts/get", "prompts/get", {"name": "x"}),
        rpc("logging/setLevel", "logging/setLevel", {"level": "info"}),
        rpc("unknown method", "nope/nope"),
        rpc("tools/call no name", "tools/call", {}),
        rpc("tools/call string arguments", "tools/call", {"name": "health", "arguments": "x"}),
        call("unknown tool", "nope"),
        call("health tool", "health", {}, health_result),
        call("health tool extra argument", "health", {"a": 1}, health_result),
        call("list_indicators tool", "list_indicators"),
        call("metadata tool", "metadata"),
    ]
    return cases


def mcp_compute_cases(bars: list[dict[str, Any]]) -> list[Case]:
    few = bars[:60]
    rsi = {"rsi": True}
    exact: dict[str, Any] = {
        "empty bars": {"bars": [], "indicators": rsi},
        "empty indicators": {"bars": few, "indicators": {}},
        "too many bars": {"bars": one_bar_more(bars), "indicators": rsi},
        "unknown type": {"bars": few, "indicators": {"nope": True}},
        "unknown parameter": {"bars": few, "indicators": {"rsi": {"zz": 1}}},
        "type not a string": {"bars": few, "indicators": {"out": {"type": 5}}},
        "insufficient bars": {"bars": bars[:20], "indicators": {"rsi": {"length": 30}}},
        "insufficient quoted key": {"bars": bars[:20], "indicators": {"it's": {"type": "ema"}}},
        "arguments as strings": {"bars": json.dumps(few), "indicators": json.dumps(rsi)},
        "extra argument": {"bars": few, "indicators": rsi, "zz": 1},
        "no bars": {"indicators": rsi},
        "bars not a list": {"bars": "x", "indicators": rsi},
        "indicators not an object": {"bars": few, "indicators": [1]},
        "symbol not a string": {"bars": few, "indicators": rsi, "symbol": 5},
        "bar without prices": {"bars": [{"time": 1}], "indicators": rsi},
        "long timeframe": {"bars": few, "indicators": rsi, "timeframe": "t" * 33},
        "spec false": {"bars": few, "indicators": {"rsi": False}},
        "indicator code raises": {"bars": few, "indicators": {"sma": {"length": 1}}},
        "validation raises": {"bars": few, "indicators": {"vwap": {"sessionOffset": "5\u017f"}}},
        "out of range time": {"bars": last_time(few, OUT_OF_RANGE_TIME), "indicators": rsi},
        "int64 max time": {"bars": last_time(few, INT64_MAX_TIME), "indicators": rsi},
        "huge time": {"bars": last_time(few, HUGE_TIME), "indicators": rsi},
        "high below low": {"bars": [{**few[0], "high": few[0]["low"] - 1}], "indicators": rsi},
        "repeated time": {"bars": [few[0], few[0]], "indicators": rsi},
        "bars bad json string": {"bars": "[", "indicators": rsi},
        "indicators number string": {"bars": few, "indicators": "5"},
        "bars nan string": {"bars": "[NaN]", "indicators": rsi},
        "bars null": {"bars": None, "indicators": rsi},
        "long symbol": {"bars": few, "indicators": rsi, "symbol": "s" * 129},
    }
    cases = [call(f"compute {name}", "compute", args) for name, args in exact.items()]
    cases += [
        call("compute without arguments", "compute"),
        rpc("compute null arguments", "tools/call", {"name": "compute", "arguments": None}),
    ]
    return cases


def mcp_transport_cases() -> list[Case]:
    ping = encode({"jsonrpc": "2.0", "id": 1, "method": "ping"})
    listing = encode({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})

    def post(name: str, headers: dict[str, str], body: bytes, view: View = whole) -> Case:
        return Case(name, "POST", "/mcp", view, headers, body)

    def message(name: str, value: Any, view: View = whole) -> Case:
        return post(name, MCP_HEADERS, encode(value), view)

    def with_headers(**extra: str) -> dict[str, str]:
        return {**MCP_HEADERS, **{key.replace("_", "-"): value for key, value in extra.items()}}

    json_only = {"content-type": JSON_TYPE, "accept": JSON_TYPE}
    return [
        post("json accept only", json_only, ping),
        post("text content type", with_headers(content_type="text/plain"), ping),
        post("longer content type", with_headers(content_type="application/jsonx"), ping),
        post("empty accept", with_headers(accept=""), ping),
        post("any accept", with_headers(accept="*/*"), ping),
        post("parse error", MCP_HEADERS, b"{", rpc_error_code),
        message("not a message", {"id": 1, "method": "ping"}, rpc_error_code),
        message("batch", [{"jsonrpc": "2.0", "id": 1, "method": "ping"}], rpc_error_code),
        message(
            "params array",
            {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": [1]},
            rpc_error_code,
        ),
        message("notification", {"jsonrpc": "2.0", "method": "notifications/initialized"}),
        message("null id", {"jsonrpc": "2.0", "id": None, "method": "ping"}),
        message("client response", {"jsonrpc": "2.0", "id": 1, "result": {}}),
        message("string id", {"jsonrpc": "2.0", "id": 'a"b', "method": "ping"}),
        post("bad protocol version", with_headers(mcp_protocol_version="1.0"), listing),
        post("good protocol version", with_headers(mcp_protocol_version="2025-06-18"), ping),
        post("session id ignored", with_headers(mcp_session_id="abc"), ping),
        post("origin ignored", with_headers(origin="http://example.invalid"), ping),
        Case("GET without stream", "GET", "/mcp", whole, {"accept": JSON_TYPE}),
        Case("DELETE", "DELETE", "/mcp", whole, {}),
        Case("PUT", "PUT", "/mcp", method_not_allowed, {}),
    ]


def run_case(case: Case, blood: Send, python: Send, shown: int) -> bool:
    fields: dict[str, Any] = {"case": case.name}
    out = Differences()
    try:
        got = case.view(blood(case.method, case.path, case.headers, case.body))
        want = case.view(python(case.method, case.path, case.headers, case.body))
    except (VerificationError, requests.RequestException, LookupError, TypeError) as err:
        logger.error("case could not be compared", exc_info=err, extra=fields)
        return False
    compare("answer", got, want, out)
    fields["worst_relative"] = out.worst_relative
    if not out.count:
        logger.info("match", extra=fields)
        return True
    logger.error("mismatch", extra={**fields, "differences": out.count, "first": out.paths[:shown]})
    return False


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port: int = sock.getsockname()[1]
    return port


def server_env(port: int) -> dict[str, str]:
    return {
        **os.environ,
        "PORT": str(port),
        "HOST": HOST,
        "WORKERS": str(WORKERS),
        "MAX_BARS": str(MAX_BARS),
        "LOG_LEVEL": "info",
    }


def wait_for_health(port: int, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise CliError(f"server exited {process.returncode} while starting")
        try:
            response = requests.get(f"http://{HOST}:{port}/health", timeout=1)
        except requests.ConnectionError as err:
            logger.debug("server not listening yet", exc_info=err, extra={"port": port})
            time.sleep(HEALTH_POLL_SECONDS)
            continue
        if response.status_code == HTTPStatus.OK:
            return
        time.sleep(HEALTH_POLL_SECONDS)
    raise CliError(f"server on port {port} did not become healthy")


@contextlib.contextmanager
def running(command: list[str], port: int, log_name: str) -> Iterator[subprocess.Popen[bytes]]:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with (LOG_DIR / log_name).open("wb") as log_file:
        process = subprocess.Popen(
            command, env=server_env(port), stdout=log_file, stderr=log_file, cwd=ROOT
        )
        try:
            wait_for_health(port, process)
            yield process
        finally:
            process.terminate()
            try:
                process.wait(timeout=STOP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired as err:
                logger.warning(
                    "server ignored SIGTERM, killing", exc_info=err, extra={"log": log_name}
                )
                process.kill()
                process.wait()


def blood_sender(port: int) -> Send:
    def send(method: str, path: str, headers: dict[str, str], body: bytes) -> Answer:
        response = requests.request(
            method,
            f"http://{HOST}:{port}{path}",
            headers=headers,
            data=body,
            timeout=REQUEST_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
        lowered = {key.lower(): value for key, value in response.headers.items()}
        return Answer(response.status_code, lowered, response.content)

    return send


def check_health_and_metadata(blood: Send, python: Send) -> list[str]:
    failures = []
    package = (ROOT / "wicks" / "package.blood").read_text(encoding="utf-8")
    version = package.split('version: "')[1].split('"')[0]
    got = blood("GET", "/health", {}, b"")
    want = python("GET", "/health", {}, b"")
    if got.status != want.status or got.json() != {**want.json(), "version": version}:
        failures.append("health")
        logger.error("mismatch", extra={"case": "health", "got": got.json(), "want": want.json()})
    got = blood("GET", "/metadata", {}, b"")
    want = python("GET", "/metadata", {}, b"")
    if (got.status, got.body) != (want.status, want.body):
        failures.append("metadata bytes")
        logger.error("mismatch", extra={"case": "metadata", "got_bytes": len(got.body)})
    logger.info("health and metadata checked", extra={"metadata_bytes": len(want.body)})
    return failures


def check_server_only(blood: Send, binary: Path, port: int) -> list[str]:
    """Behavior wickworks has no counterpart for: the body cap and `wicks healthcheck`."""
    failures = []
    oversized = b" " * OVERSIZED_BODY_BYTES
    for path in ("/", "/mcp"):
        answer = blood("POST", path, MCP_HEADERS, oversized)
        if answer.status != HTTPStatus.REQUEST_ENTITY_TOO_LARGE or "detail" not in answer.json():
            failures.append(f"body cap {path}")
            logger.error("mismatch", extra={"case": "body cap", "status": answer.status})
    probes = (("up", port, 0, 0), ("down", free_port(), 1, 1))
    for name, probed_port, code, error_lines in probes:
        done = subprocess.run(
            [str(binary), "healthcheck"],
            env=server_env(probed_port),
            capture_output=True,
            text=True,
            timeout=REQUEST_TIMEOUT_SECONDS,
            check=False,
        )
        got = (done.returncode, done.stdout, len(done.stderr.splitlines()))
        if got == (code, "", error_lines):
            continue
        failures.append(f"healthcheck {name}")
        logger.error(
            "mismatch",
            extra={"case": f"healthcheck {name}", "code": done.returncode, "stderr": done.stderr},
        )
    failures += check_event_stream(port)
    logger.info("server only checks done", extra={"failed": len(failures)})
    return failures


def check_event_stream(port: int) -> list[str]:
    """GET /mcp opens a server-sent event stream that stays open and quiet.

    The in-process client cannot hold a stream open, so only the binary is checked, against the
    headers wickworks' MCP transport writes.
    """
    want_headers = {
        "cache-control": "no-cache, no-transform",
        "connection": "keep-alive",
        "content-type": EVENT_STREAM_TYPE,
        "x-accel-buffering": "no",
    }
    with requests.get(
        f"http://{HOST}:{port}/mcp",
        headers={"accept": EVENT_STREAM_TYPE},
        stream=True,
        timeout=(REQUEST_TIMEOUT_SECONDS, STREAM_QUIET_SECONDS),
    ) as response:
        got_headers = {key: response.headers.get(key) for key in want_headers}
        try:
            first = next(response.iter_content(chunk_size=1), b"")
        except requests.RequestException as err:
            logger.debug("stream stayed quiet", extra={"reason": type(err).__name__})
            first = b""
            quiet = True
        else:
            quiet = False
    if response.status_code == HTTPStatus.OK and got_headers == want_headers and quiet:
        logger.info("match", extra={"case": "GET /mcp stream"})
        return []
    logger.error(
        "mismatch",
        extra={
            "case": "GET /mcp stream",
            "status": response.status_code,
            "headers": got_headers,
            "first_byte": first.decode(errors="replace"),
        },
    )
    return ["GET /mcp stream"]


def check_parity(binary: Path, fixtures: list[Path], shown: int) -> int:
    # wickworks configures the root logger on import, so it is imported after configure_logging.
    from fastapi.testclient import TestClient
    from wickworks.server import app

    port = free_port()
    blood = blood_sender(port)
    failures: list[str] = []
    with (
        running([str(binary), "serve"], port, "server_parity_wicks.log") as server,
        TestClient(app, follow_redirects=False, raise_server_exceptions=False) as client,
    ):

        def python(method: str, path: str, headers: dict[str, str], body: bytes) -> Answer:
            response = client.request(method, path, headers=headers, content=body)
            lowered = {key.lower(): value for key, value in response.headers.items()}
            return Answer(response.status_code, lowered, response.content)

        bars = read_bars(BARS_DIR / f"{BENCH_FIXTURE}.csv")
        cases = rest_cases(bars) + routing_cases() + mcp_protocol_cases()
        cases += mcp_compute_cases(bars) + mcp_transport_cases()
        for path in fixtures:
            cases += compute_cases(path)
        failures += check_health_and_metadata(blood, python)
        failures += [case.name for case in cases if not run_case(case, blood, python, shown)]
        failures += check_server_only(blood, binary, port)
    if server.returncode != 0:
        failures.append("shutdown")
        logger.error("server did not exit cleanly", extra={"code": server.returncode})
    logger.info(
        "server parity done",
        extra={"cases": len(cases), "failed": len(failures), "names": failures},
    )
    return len(failures)


def bench_client(port: int, body: bytes, seconds: float) -> int:
    """Send requests one after another on a kept connection and count the good answers."""
    connection = http.client.HTTPConnection(HOST, port, timeout=REQUEST_TIMEOUT_SECONDS)
    deadline = time.monotonic() + seconds
    done = 0
    while time.monotonic() < deadline:
        connection.request("POST", "/", body=body, headers=JSON_HEADERS)
        response = connection.getresponse()
        response.read()
        if response.status != HTTPStatus.OK:
            raise VerificationError(f"benchmark request answered {response.status}")
        done += 1
    connection.close()
    return done


def bench(binary: Path) -> None:
    path = BARS_DIR / f"{BENCH_FIXTURE}.csv"
    body = encode(request_body(path, read_bars(path), BENCH_INDICATORS))
    uvicorn = [sys.executable, "-m", "uvicorn", "wickworks.server:app", "--host", HOST]
    servers: dict[str, Callable[[int], list[str]]] = {
        "blood-wicks": lambda port: [str(binary), "serve"],
        "wickworks": lambda port: [*uvicorn, "--port", str(port), "--workers", str(WORKERS)],
    }
    for name, command in servers.items():
        port = free_port()
        with running(command(port), port, f"server_bench_{name}.log"):
            # A warm-up, so compilation and caches of the first requests are not measured.
            bench_client(port, body, BENCH_WARMUP_SECONDS)
            for clients in BENCH_CLIENTS:
                with multiprocessing.Pool(clients) as pool:
                    counts = pool.starmap(bench_client, [(port, body, BENCH_SECONDS)] * clients)
                logger.info(
                    "benchmark",
                    extra={
                        "server": name,
                        "clients": clients,
                        "workers": WORKERS,
                        "requests": sum(counts),
                        "requests_per_second": round(sum(counts) / BENCH_SECONDS, 1),
                        "body_bytes": len(body),
                    },
                )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="append", help="a fixtures/bars file stem")
    parser.add_argument("--show", type=int, default=DEFAULT_SHOWN_DIFFERENCES)
    parser.add_argument("--bench", action="store_true", help="also measure requests per second")
    args = parser.parse_args()
    configure_logging("server_parity")
    for noisy in ("httpx", "mcp", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    binary = Path(os.environ.get("WICKS_BINARY", DEFAULT_BINARY))
    fixtures = sorted(BARS_DIR.glob("*.csv"))
    if args.fixture:
        fixtures = [path for path in fixtures if path.stem in args.fixture]
    failed = check_parity(binary, fixtures, args.show)
    if args.bench:
        bench(binary)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
