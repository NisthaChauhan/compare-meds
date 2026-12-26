"""Tests for the page, run by Streamlit's test tool with saved labels."""

import json
from pathlib import Path

import pytest
import streamlit as st
from fake_model import FakeModel
from streamlit.testing.v1 import AppTest

import fda_client
import search
from fda_client import FDAError, SearchResult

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


DISCLAIMER = "Demo project, not medical advice."
NOT_FOUND = "Not found in this label"

LABELS = {
    "advil": load("ibuprofen"),
    "tylenol": load("acetaminophen"),
    "warfarin": load("warfarin"),
    # Made-up record: almost every field is missing.
    "sparse": {"set_id": "sparse-id", "openfda": {"generic_name": ["SPARSE"]}},
}


@pytest.fixture
def app(monkeypatch):
    def fake_search(name, product_type=None, limit=25):
        if name == "offline":
            raise FDAError("Could not reach openFDA.")
        if name in LABELS:
            return SearchResult([LABELS[name]], 40)
        return SearchResult([], 0)

    monkeypatch.setattr(fda_client, "search_labels", fake_search)
    monkeypatch.setattr(search, "MiniLM", FakeModel)
    st.cache_data.clear()
    st.cache_resource.clear()
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()


def choose(app, first=None, second=None):
    """Search for and pick a product on one or both sides."""
    for box, name in zip(app.text_input, (first, second)):
        if name:
            box.set_value(name)
    app.run()
    for picker in app.selectbox:
        picker.select_index(0)
    return app.run()


def ask(app, question):
    return app.text_input(key="question").set_value(question).run()


def infos(app):
    return [info.value for info in app.info]


def shown_text(app):
    return [element.value for element in app.text]


def test_start_page(app):
    assert not app.exception
    assert app.warning[0].value == "Demo project, not medical advice."
    assert len(app.text_input) == 3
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


def test_misspelled_name_gets_a_hint_without_a_guess(app):
    app.text_input[0].set_value("ibuprofin").run()
    assert infos(app) == [
        "No match found. Check the spelling or try the generic name."
    ]


def test_no_match_with_a_filter_suggests_all_types(app):
    app.radio[0].set_value("Prescription")
    app.text_input[0].set_value("ibuprofin").run()
    assert infos(app)[0].endswith("You can also set Product type to All.")


def test_same_label_twice_shows_a_notice_and_the_comparison(app):
    choose(app, "tylenol", "tylenol")
    assert "Both sides show the same label." in infos(app)
    assert [header.value for header in app.header] == HEADINGS
    assert shown_text(app).count(LABELS["tylenol"]["warnings"][0]) == 2


def test_different_labels_get_no_same_label_notice(app):
    choose(app, "advil", "tylenol")
    assert "Both sides show the same label." not in infos(app)


def test_missing_sections_say_not_found_and_explain_it(app):
    choose(app, "sparse")
    assert not app.exception
    assert infos(app) == [NOT_FOUND] * 7
    assert any("does not tell you anything about risk" in c.value for c in app.caption)
    assert f"Brand name: {NOT_FOUND}" in shown_text(app)


def test_generic_name_heads_sections_when_brand_is_missing(app):
    choose(app, "sparse")
    assert shown_text(app).count("SPARSE") == 7


def test_one_side_failing_leaves_the_other_usable(app):
    choose(app, "offline", "warfarin")
    assert not app.exception
    assert app.error[0].value == "Could not reach openFDA."
    assert LABELS["warfarin"]["boxed_warning"][0] in shown_text(app)


@pytest.mark.parametrize(
    "first, second",
    [
        (None, None),
        ("ibuprofin", None),
        ("offline", None),
        ("advil", None),
        ("advil", "warfarin"),
        ("tylenol", "tylenol"),
        ("sparse", "sparse"),
    ],
)
def test_disclaimer_is_always_shown(app, first, second):
    choose(app, first, second)
    assert not app.exception
    assert [warning.value for warning in app.warning] == [DISCLAIMER]


def test_question_shows_exact_text_with_every_field_name(app):
    choose(app, "tylenol")
    before = shown_text(app)
    ask(app, "ask a doctor before use if you have liver disease")
    assert not app.exception
    assert [header.value for header in app.header] == ["Closest label text", *HEADINGS]
    # The first text is the product name; the next is the best match.
    assert shown_text(app)[1] == LABELS["tylenol"]["ask_doctor"][0].strip()
    assert "**Warnings, Ask doctor**" in [m.value for m in app.markdown]
    # The comparison below is unchanged.
    assert shown_text(app)[-len(before) :] == before


def test_both_labels_are_searched(app):
    choose(app, "advil", "tylenol")
    ask(app, "zebra tractor")
    message = "No close match found. Check the full label."
    assert infos(app).count(message) == 2
    assert [header.value for header in app.header][1:] == HEADINGS


def test_question_without_a_product_asks_for_one(app):
    ask(app, "stomach bleeding")
    assert infos(app) == ["Choose a product to search its label."]


def test_model_is_not_loaded_without_a_question(app, monkeypatch):
    def fail():
        raise AssertionError("The model should not load.")

    monkeypatch.setattr(search, "MiniLM", fail)
    choose(app, "advil", "tylenol")
    assert not app.exception
    assert not app.error


def test_comparison_survives_a_model_failure(app, monkeypatch):
    def fail():
        raise OSError("no download")

    monkeypatch.setattr(search, "MiniLM", fail)
    choose(app, "advil")
    ask(app, "stomach bleeding")
    assert not app.exception
    assert "could not start" in app.error[0].value
    assert [header.value for header in app.header] == HEADINGS


def test_model_and_labels_are_prepared_only_once(app, monkeypatch):
    loaded, indexed = [], []

    def count_model():
        loaded.append(1)
        return FakeModel()

    real_build = search.build_index

    def count_index(record, model):
        indexed.append(record["set_id"])
        return real_build(record, model)

    monkeypatch.setattr(search, "MiniLM", count_model)
    monkeypatch.setattr(search, "build_index", count_index)
    choose(app, "advil", "tylenol")
    ask(app, "stomach bleeding")
    ask(app, "liver disease")
    assert len(loaded) == 1
    assert len(indexed) == 2


def test_our_own_wording_makes_no_safety_claims():
    source = "".join(
        (ROOT / name).read_text() for name in ("app.py", "sections.py", "search.py")
    )
    for phrase in ("safer", "better", "no risk", "safe to", "taken together"):
        assert phrase not in source.lower()
