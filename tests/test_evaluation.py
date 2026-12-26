"""Check the evaluation itself. The real model is not used here."""

from fake_model import FakeModel

from evaluation.evaluate import (
    hit_rank,
    keyword_search,
    load_label,
    load_questions,
    normalize,
)
from search import Passage, split_label


def passage(text):
    return Passage(("warnings",), "", text)


def test_every_expected_sentence_can_be_found():
    questions = load_questions()
    assert len(questions) == 15
    for item in questions:
        passages = split_label(load_label(item["label"]), FakeModel())
        for sentence in item["expected_any_of"]:
            assert any(
                normalize(sentence) in normalize(p.full_text) for p in passages
            )


def test_keyword_search_ranks_by_shared_words_and_ignores_common_ones():
    passages = [passage("It is for you"), passage("liver"), passage("liver disease")]
    found = keyword_search("Is it for liver disease?", passages)
    assert found == [passages[2], passages[1]]


def test_hit_rank():
    passages = [passage("one"), passage("two  words here")]
    assert hit_rank(passages, ["missing", "two words"]) == 2
    assert hit_rank(passages, ["missing"]) is None
