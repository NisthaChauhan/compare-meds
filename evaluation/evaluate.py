"""Score the 15 final questions: search by meaning against simple keyword search.

Run from the project folder: python -m evaluation.evaluate

A hit means an expected sentence is inside one of the top 3 passages. The questions
were written and reviewed before scoring. Do not change them to improve a score.
"""

import json
import re
from pathlib import Path

from search import MIN_SCORE, TOP_K, MiniLM, build_index, find_matches

FOLDER = Path(__file__).parent
FIXTURES = FOLDER.parent / "tests" / "fixtures"

COMMON_WORDS = set(
    "a about an and any are as at be by can could do does for from go has have how i "
    "if in into is it its may me my of on or should so some someone than that the "
    "their them there these they this to too up was what when which who will with "
    "would you your".split()
)


def load_questions():
    return json.loads((FOLDER / "questions.json").read_text(encoding="utf-8"))


def load_label(name):
    text = (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
    return json.loads(text)["results"][0]


def normalize(text):
    return " ".join(text.split())


def key_words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - COMMON_WORDS


def keyword_search(question, passages, top_k=TOP_K):
    """Rank passages by how many question words they contain. Ties keep label order."""
    wanted = key_words(question)
    counts = [len(wanted & key_words(passage.full_text)) for passage in passages]
    ranked = sorted(range(len(passages)), key=lambda i: -counts[i])
    return [passages[i] for i in ranked[:top_k] if counts[i] > 0]


def hit_rank(passages, expected):
    """Return 1, 2 or 3 for the first passage with an expected text, else None."""
    for rank, passage in enumerate(passages, start=1):
        text = normalize(passage.full_text)
        if any(normalize(sentence) in text for sentence in expected):
            return rank
    return None


def main():
    model = MiniLM()
    indexes, rows = {}, []
    for item in load_questions():
        label, question = item["label"], item["question"]
        if label not in indexes:
            indexes[label] = build_index(load_label(label), model)
        index = indexes[label]

        matches = find_matches(question, index, model, min_score=-1)
        shown = [match for match in matches if match.score >= MIN_SCORE]
        ranks = [
            hit_rank([match.passage for match in matches], item["expected_any_of"]),
            hit_rank([match.passage for match in shown], item["expected_any_of"]),
            hit_rank(
                keyword_search(question, index.passages), item["expected_any_of"]
            ),
        ]
        rows.append((label, question, ranks, matches))

    print("Rank of the expected text in the top 3 (- means missed)\n")
    print(f"{'Model':7}{'Model, min ' + str(MIN_SCORE):17}{'Keyword':9}Question")
    for label, question, ranks, _ in rows:
        cells = [str(rank or "-") for rank in ranks]
        print(f"{cells[0]:7}{cells[1]:17}{cells[2]:9}{label}: {question}")

    print("\nTop-3 hit rate")
    for name in [*indexes, "all"]:
        chosen = [row for row in rows if name in (row[0], "all")]
        hits = [sum(row[2][i] is not None for row in chosen) for i in range(3)]
        size = len(indexes[name].passages) if name in indexes else ""
        print(
            f"{name:14} passages {size!s:5} model {hits[0]}/{len(chosen)}  "
            f"model with minimum {hits[1]}/{len(chosen)}  "
            f"keyword {hits[2]}/{len(chosen)}"
        )

    print("\nWhat the model returned when it missed or fell below the minimum")
    for label, question, ranks, matches in rows:
        if ranks[1] is None:
            print(f"\n{label}: {question}")
            for match in matches:
                print(f"  {match.score:.2f} {normalize(match.passage.full_text)[:150]}")


if __name__ == "__main__":
    main()
