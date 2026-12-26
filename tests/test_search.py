"""Tests for search, using a fake model so that no download or network is needed."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

from search import MAX_PIECES, Passage, build_index, find_matches, split_label
from sections import get_sections

FIXTURES = Path(__file__).parent / "fixtures"
LABELS = ["ibuprofen", "acetaminophen", "warfarin", "ibuprofen_rx"]


class FakeModel:
    """Counts words and punctuation as pieces. Shared words make texts similar."""

    SIZE = 4096

    def __init__(self):
        self.slots = {}

    def count_pieces(self, texts):
        return [len(re.findall(r"\w+|[^\w\s]", text)) for text in texts]

    def encode(self, texts):
        vectors = np.zeros((len(texts), self.SIZE))
        for row, text in enumerate(texts):
            for word in re.findall(r"\w+", text.lower()):
                vectors[row, self.slots.setdefault(word, len(self.slots))] += 1
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(lengths == 0, 1, lengths)


@pytest.fixture
def model():
    return FakeModel()


def load(name):
    text = (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
    return json.loads(text)["results"][0]


def otc(**fields):
    return {"openfda": {"product_type": ["HUMAN OTC DRUG"]}, **fields}


def texts(record, model):
    return [passage.full_text for passage in split_label(record, model)]


def squash(text):
    return "".join(text.split())


@pytest.mark.parametrize("name", LABELS)
def test_no_text_is_lost_or_changed(name, model):
    record = load(name)
    passages = split_label(record, model)
    for section in get_sections(record):
        for field in section.fields:
            for item in field.items:
                # Remove each passage found in this field; only a title may be left.
                rest = squash(item)
                own = [p for p in passages if field.name in p.fields]
                for passage in sorted(own, key=lambda p: -len(p.text)):
                    rest = rest.replace(squash(passage.text), "")
                assert rest in ("", "Warnings")
    source = [
        " ".join(item.split())
        for section in get_sections(record)
        for field in section.fields
        for item in field.items
    ]
    for passage in passages:
        for part in (passage.lead_in, passage.text):
            assert any(" ".join(part.split()) in item for item in source)


@pytest.mark.parametrize("name", LABELS)
def test_every_passage_fits_the_model(name, model):
    counts = model.count_pieces(texts(load(name), model))
    assert max(counts) <= MAX_PIECES


def test_bullets_stay_with_their_lead_in(model):
    text = "Do not take in case of: • kidney disease • liver disease. Ask first."
    assert texts({"contraindications": [text]}, model) == [
        "Do not take in case of: • kidney disease • liver disease.",
        "Ask first.",
    ]


def test_bullet_after_a_full_sentence_stays_in_its_list(model):
    text = "Do not use • with X. If you are not sure, ask. • if allergic"
    assert texts({"contraindications": [text]}, model) == [text]


def test_otc_warnings_split_at_standard_phrases(model):
    text = (
        "Warnings Do not use if allergic Ask a doctor before use if you have "
        "asthma ulcers Stop use and ask a doctor if pain gets worse"
    )
    assert texts(otc(warnings=[text]), model) == [
        "Do not use if allergic",
        "Ask a doctor before use if you have asthma ulcers",
        "Stop use and ask a doctor if pain gets worse",
    ]


def test_long_list_is_divided_with_its_lead_in_repeated(model):
    bullets = " ".join(f"• condition number {i}" for i in range(150))
    lead_in = "Do not use if you have:"
    passages = split_label({"contraindications": [f"{lead_in} {bullets}"]}, model)
    assert len(passages) > 1
    assert all(passage.full_text.startswith(lead_in) for passage in passages)
    assert all(passage.text.startswith("•") for passage in passages[1:])
    assert max(model.count_pieces([p.full_text for p in passages])) <= MAX_PIECES


def test_long_text_without_bullets_or_spaces_is_still_divided(model):
    text = "-".join(str(number) for number in range(600))
    passages = split_label({"warnings": [text]}, model)
    assert len(passages) > 1
    assert "".join(passage.text for passage in passages) == text


@pytest.mark.parametrize(
    "text",
    [
        "Take with food, e.g. Bread or rice.",
        "The dose is 2.5 mg daily.",
        "Bleeding can be fatal. ( 5.1 )",
    ],
)
def test_text_is_not_split_in_the_wrong_place(text, model):
    assert texts({"warnings": [text]}, model) == [text]


def test_identical_passages_are_merged_and_list_every_field(model):
    record = otc(
        warnings=["Do not use if allergic Stop use and ask a doctor if dizzy"],
        do_not_use=["Do not use if  allergic"],
    )
    first, second = split_label(record, model)
    assert first == Passage(("warnings", "do_not_use"), "", "Do not use if allergic")
    assert second.fields == ("warnings",)


def test_matches_are_limited_and_best_first(model):
    record = {"warnings": ["Red cats. Blue cats. Green cats sleep. Dogs bark."]}
    index = build_index(record, model)
    matches = find_matches("green cats", index, model, min_score=0)
    assert len(matches) == 3
    assert matches[0].passage.text == "Green cats sleep."
    scores = [match.score for match in matches]
    assert scores == sorted(scores, reverse=True)


def test_nothing_is_returned_below_the_minimum_score(model):
    index = build_index({"warnings": ["Dogs bark."]}, model)
    assert find_matches("tractor", index, model, min_score=0.1) == []


def test_long_passage_is_found_by_one_phrase_and_returned_whole(model):
    filler = " ".join(f"word{i}" for i in range(100))
    text = f"{filler} green cats sleep {filler}"
    index = build_index({"warnings": [text]}, model)
    matches = find_matches("green cats sleep", index, model, min_score=0.3)
    assert [match.passage.text for match in matches] == [text]


def test_label_without_text_has_no_matches(model):
    index = build_index({}, model)
    assert index.passages == []
    assert find_matches("anything", index, model) == []


@pytest.mark.parametrize(
    "question, message", [("  ", "Enter a question"), ("why " * 300, "too long")]
)
def test_unusable_questions_are_rejected(question, message, model):
    with pytest.raises(ValueError, match=message):
        find_matches(question, build_index({}, model), model)
