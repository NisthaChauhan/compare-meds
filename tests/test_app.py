"""Tests for the page, run by Streamlit's test tool with saved labels."""

import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import fda_client
from fda_client import SearchResult

ROOT = Path(__file__).parent.parent
HEADINGS = [
    "Product",
    "Warnings",
    "Interactions",
    "Active ingredient",
    "Uses",
    "Dosage",
    "Side effects",
    "Pregnancy",
]


def load(name):
    path = ROOT / "tests" / "fixtures" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))["results"][0]


LABELS = {"advil": load("ibuprofen"), "warfarin": load("warfarin")}


@pytest.fixture
def app(monkeypatch):
    def fake_search(name, product_type=None, limit=25):
        if name in LABELS:
            return SearchResult([LABELS[name]], 40)
        return SearchResult([], 0)

    monkeypatch.setattr(fda_client, "search_labels", fake_search)
    st.cache_data.clear()
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()


def shown_text(app):
    return [element.value for element in app.text]


def test_start_page(app):
    assert not app.exception
    assert app.warning[0].value == "Demo project, not medical advice."
    assert len(app.text_input) == 2
    assert not app.header


def test_nothing_is_preselected(app):
    app.text_input[0].set_value("advil").run()
    assert app.selectbox[0].value is None
    assert "first 1 of 40 matches" in app.caption[0].value
    assert not app.header


def test_two_labels_are_compared_in_order_with_exact_text(app):
    app.text_input[0].set_value("advil")
    app.text_input[1].set_value("warfarin").run()
    app.selectbox[0].select_index(0)
    app.selectbox[1].select_index(0).run()

    assert not app.exception
    assert app.warning[0].value == "Demo project, not medical advice."
    assert [header.value for header in app.header] == HEADINGS

    text = shown_text(app)
    for item in LABELS["advil"]["warnings"] + LABELS["advil"]["active_ingredient"]:
        assert item in text
    for item in LABELS["warfarin"]["boxed_warning"]:
        assert item in text
    assert "Label effective date: 2026-11-03" in text
    # Advil's label has no side effects field.
    assert [info.value for info in app.info] == ["Not found in this label"]


def test_new_search_clears_the_old_choice(app):
    app.text_input[0].set_value("advil").run()
    app.selectbox[0].select_index(0).run()
    app.text_input[0].set_value("warfarin").run()
    assert app.selectbox[0].value is None


def test_no_match(app):
    app.text_input[0].set_value("ibuprofin").run()
    assert app.info[0].value == "No match found."
