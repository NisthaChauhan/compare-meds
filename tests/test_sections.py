"""Tests for sections, using real labels saved unedited from openFDA."""

import copy
import json
from pathlib import Path

import pytest

from sections import NOT_FOUND, get_product, get_sections

FIXTURES = Path(__file__).parent / "fixtures"
LABELS = ["ibuprofen", "acetaminophen", "warfarin", "ibuprofen_rx"]


def load(name):
    text = (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
    return json.loads(text)["results"][0]


def by_heading(record):
    return {section.heading: section.fields for section in get_sections(record)}


def names(fields):
    return [field.name for field in fields]


@pytest.mark.parametrize("record", [load(name) for name in LABELS] + [{}])
def test_every_section_is_returned_in_order(record):
    assert [section.heading for section in get_sections(record)] == [
        "Warnings",
        "Interactions",
        "Active ingredient",
        "Uses",
        "Dosage",
        "Side effects",
        "Pregnancy",
    ]


@pytest.mark.parametrize("name", LABELS)
def test_text_is_identical_to_the_source(name):
    record = load(name)
    original = copy.deepcopy(record)
    for section in get_sections(record):
        for field in section.fields:
            if field.name == "openfda.substance_name":
                assert field.items == original["openfda"]["substance_name"]
            else:
                assert field.items == original[field.name]
    assert record == original


def test_otc_label_fields():
    found = by_heading(load("ibuprofen"))
    assert names(found["Warnings"]) == [
        "warnings",
        "do_not_use",
        "stop_use",
        "ask_doctor",
        "when_using",
    ]
    assert names(found["Interactions"]) == ["ask_doctor_or_pharmacist"]
    assert names(found["Uses"]) == ["purpose", "indications_and_usage"]
    assert names(found["Pregnancy"]) == ["pregnancy_or_breast_feeding"]


def test_prescription_label_fields():
    found = by_heading(load("warfarin"))
    assert names(found["Warnings"]) == [
        "boxed_warning",
        "warnings_and_cautions",
        "contraindications",
    ]
    assert names(found["Interactions"]) == ["drug_interactions"]
    assert names(found["Side effects"]) == ["adverse_reactions"]
    assert names(found["Pregnancy"]) == ["pregnancy", "use_in_specific_populations"]


def test_older_prescription_label_fields():
    found = by_heading(load("ibuprofen_rx"))
    assert names(found["Warnings"]) == [
        "boxed_warning",
        "warnings",
        "contraindications",
        "precautions",
        "general_precautions",
    ]
    assert names(found["Pregnancy"]) == ["pregnancy", "nursing_mothers"]


def test_lactation_is_shown_if_a_label_has_it():
    # Made-up record: no real label had this field when it was added.
    found = by_heading({"lactation": ["Example text"]})
    assert found["Pregnancy"] == [("lactation", ["Example text"])]


def test_every_item_of_a_field_is_kept():
    active = by_heading(load("ibuprofen"))["Active ingredient"][0]
    assert active.name == "active_ingredient"
    assert len(active.items) > 1


def test_missing_section_has_no_fields():
    assert by_heading(load("ibuprofen"))["Side effects"] == []


def test_blank_text_counts_as_missing():
    assert by_heading({"adverse_reactions": ["", "  "]})["Side effects"] == []


def test_active_ingredient_falls_back_to_substance_name():
    record = load("warfarin")
    assert "active_ingredient" not in record
    active = by_heading(record)["Active ingredient"]
    assert names(active) == ["openfda.substance_name"]
    assert active[0].items == record["openfda"]["substance_name"]


def test_product_details():
    product = get_product(load("ibuprofen"))
    assert product["brand_name"] == "ADVIL"
    assert product["generic_name"] == "IBUPROFEN"
    assert product["product_type"] == "HUMAN OTC DRUG"
    assert product["set_id"] == "1a665e64-9f30-be37-4a83-38789f1f1e89"
    assert product["effective_time"].isdigit()


def test_missing_product_details_say_not_found():
    assert set(get_product({}).values()) == {NOT_FOUND}
    assert NOT_FOUND == "Not found in this label"
