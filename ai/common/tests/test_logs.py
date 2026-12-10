import json
import logging
import sys

import pytest

from common.logs import (
    JsonFormatter,
    TextFormatter,
    error_body,
    new_request_id,
    request_id,
    setup_logging,
)


@pytest.fixture
def record():
    return logging.makeLogRecord(
        {
            "name": "gateway.llm",
            "levelname": "WARNING",
            "msg": "hit %s",
            "args": ("limit",),
            "role": "planner",
        }
    )


@pytest.fixture
def rid():
    token = request_id.set("req-1")
    yield "req-1"
    request_id.reset(token)


def test_json_line_has_message_fields_and_request_id(record, rid):
    entry = json.loads(JsonFormatter().format(record))
    assert entry["msg"] == "hit limit"
    assert (entry["level"], entry["logger"]) == ("WARNING", "gateway.llm")
    assert (entry["role"], entry["request_id"]) == ("planner", rid)
    assert entry["time"].endswith("+00:00")


def test_text_line_has_key_value_fields(record, rid):
    line = TextFormatter().format(record)
    assert line.endswith("WARNING gateway.llm: hit limit request_id=req-1 role=planner")


def test_exception_is_included(record):
    try:
        raise ValueError("boom")
    except ValueError:
        record.exc_info = sys.exc_info()
    assert "ValueError: boom" in json.loads(JsonFormatter().format(record))["exc"]


@pytest.mark.parametrize("incoming", [None, "", "a b", "x\ny", "x" * 65])
def test_unsafe_incoming_request_id_is_replaced(incoming):
    rid = new_request_id(incoming)
    assert rid != incoming
    assert len(rid) == 32


def test_safe_incoming_request_id_is_kept():
    assert new_request_id("abc-123_x.y") == "abc-123_x.y"


def test_error_body_carries_request_id(rid):
    assert error_body("too_large", "too big", limit=5) == {
        "error": {
            "code": "too_large",
            "message": "too big",
            "request_id": rid,
            "limit": 5,
        }
    }


_TOUCHED = ("", "svc", "common", "uvicorn", "uvicorn.error", "uvicorn.access")


@pytest.fixture
def clean_root():
    loggers = [logging.getLogger(name) for name in _TOUCHED]
    saved = [(lg.handlers[:], lg.level, lg.propagate, lg.disabled) for lg in loggers]
    yield logging.getLogger()
    for lg, (handlers, level, propagate, disabled) in zip(loggers, saved, strict=True):
        lg.handlers[:] = handlers
        lg.setLevel(level)
        lg.propagate, lg.disabled = propagate, disabled


def test_setup_logging_reads_env(clean_root, monkeypatch):
    monkeypatch.setenv("LOG_FORMAT", "text")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    setup_logging("svc")
    [handler] = clean_root.handlers
    assert isinstance(handler.formatter, TextFormatter)
    assert logging.getLogger("svc").level == logging.DEBUG
    assert clean_root.level == logging.WARNING  # third-party libraries


def test_uvicorn_color_message_is_not_a_field(record):
    record.color_message = "\x1b[1mhit\x1b[0m"
    assert "color_message" not in json.loads(JsonFormatter().format(record))


def test_setup_logging_rejects_unknown_format(clean_root, monkeypatch):
    monkeypatch.setenv("LOG_FORMAT", "xml")
    with pytest.raises(ValueError, match="LOG_FORMAT"):
        setup_logging()
