"""Compare minimum scores on practice questions. Needs internet access.

Run from the project folder: python -m evaluation.check_min_score

The practice labels are not used in the final evaluation, so the minimum score is
not tuned on the questions that are later used to judge the search.
"""

import json
from pathlib import Path

import requests

from fda_client import API_URL
from search import MiniLM, build_index, find_matches

QUESTIONS = Path(__file__).parent / "practice_questions.json"


def squash(text):
    return "".join(text.split())


def load_label(set_id):
    params = {"search": f'set_id:"{set_id}"', "limit": 1}
    response = requests.get(API_URL, params=params, timeout=20)
    response.raise_for_status()
    return response.json()["results"][0]


def main():
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    model = MiniLM()
    set_ids = {question["set_id"] for question in questions}
    indexes = {set_id: build_index(load_label(set_id), model) for set_id in set_ids}

    found, unanswerable = [], []
    for question in questions:
        index = indexes[question["set_id"]]
        matches = find_matches(question["question"], index, model, min_score=-1)
        if question["expect"]:
            right = [
                match.score
                for match in matches
                if any(
                    squash(text) in squash(match.passage.full_text)
                    for text in question["expect"]
                )
            ]
            found.append(max(right, default=-1))
        else:
            unanswerable.append(matches[0].score)

    print("Minimum  Expected text shown  Text shown when the label has no answer")
    for hundredths in range(20, 61, 2):
        minimum = hundredths / 100
        shown = sum(score >= minimum for score in found)
        wrong = sum(score >= minimum for score in unanswerable)
        print(f"{minimum:.2f}     {shown}/{len(found)}  {wrong}/{len(unanswerable)}")


if __name__ == "__main__":
    main()
