"""Tests for fda_client. Every response is faked, so no network is needed."""

import traceback

import pytest
import requests

import fda_client
from fda_client import OTC, FDAError, build_query, search_labels


class FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self.body = body

    def json(self):
        if self.body is None:
            raise requests.exceptions.JSONDecodeError("not JSON", "", 0)
        return self.body


@pytest.fixture
def fake_get(monkeypatch):
    """Replace requests.get. Returns a function that sets the reply or error."""
    monkeypatch.delenv("OPENFDA_API_KEY", raising=False)
    calls = []

    def use(reply):
        def get(url, **kwargs):
            calls.append(kwargs)
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(fda_client.requests, "get", get)
        return calls

    return use


FOUND = {"meta": {"results": {"total": 40}}, "results": [{"set_id": "abc"}]}


def test_query_searches_brand_or_generic():
    assert build_query("advil") == (
        '(openfda.brand_name:"advil" OR openfda.generic_name:"advil")'
    )


def test_query_applies_product_type_to_both_names():
    query = build_query("advil", OTC)
    assert query.startswith("(")
    assert query.endswith(') AND openfda.product_type:"HUMAN OTC DRUG"')


def test_query_removes_quotes_and_backslashes():
    assert build_query(' ad"vil\\  pm ') == build_query("ad vil pm")


@pytest.mark.parametrize("name", ["", "   ", '""'])
def test_blank_name_is_rejected_without_a_request(fake_get, name):
    calls = fake_get(FakeResponse(200, FOUND))
    with pytest.raises(ValueError, match="Enter a medicine name"):
        search_labels(name)
    assert calls == []


def test_returns_records_and_total(fake_get):
    calls = fake_get(FakeResponse(200, FOUND))
    result = search_labels("advil")
    assert result.records == [{"set_id": "abc"}]
    assert result.total == 40
    assert calls[0]["params"]["limit"] == 25
    assert calls[0]["timeout"] == fda_client.TIMEOUT_SECONDS
    assert "api_key" not in calls[0]["params"]


def test_no_match_is_an_empty_result(fake_get):
    fake_get(FakeResponse(404, {"error": {"code": "NOT_FOUND"}}))
    assert search_labels("ibuprofin") == ([], 0)


@pytest.mark.parametrize(
    "reply, message",
    [
        (requests.Timeout(), "too long"),
        (requests.ConnectionError(), "Could not reach"),
        (FakeResponse(429), "Too many searches"),
        (FakeResponse(503), "having problems"),
        (FakeResponse(200), "could not read"),
        (FakeResponse(200, {"unexpected": True}), "could not read"),
        (FakeResponse(404), "could not read"),
        (FakeResponse(400, {"error": {"code": "BAD_REQUEST"}}), "error 400"),
    ],
)
def test_failures_raise_a_readable_error(fake_get, reply, message):
    fake_get(reply)
    with pytest.raises(FDAError, match=message):
        search_labels("advil")


def test_api_key_is_sent_but_never_shown_in_errors(fake_get, monkeypatch):
    calls = fake_get(requests.ConnectionError("failed: ?api_key=my-secret"))
    monkeypatch.setenv("OPENFDA_API_KEY", "my-secret")
    with pytest.raises(FDAError) as caught:
        search_labels("advil")
    assert calls[0]["params"]["api_key"] == "my-secret"
    assert "my-secret" not in "".join(traceback.format_exception(caught.value))
