"""Find the label passages closest in meaning to a question.

This only finds existing label text. It never writes, rewords or summarizes any.
"""

import re
from typing import NamedTuple

import numpy as np

from sections import get_sections

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
# Pinned so that scores, and the minimum score, stay the same.
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
# The model reads 256 word pieces and ignores the rest. It adds two of its own.
MAX_PIECES = 254
# A lead-in longer than this is not repeated when a long passage is divided.
MAX_LEAD_IN_PIECES = 80

TOP_K = 3
# Chosen with evaluation/check_min_score.py, which uses separate practice questions.
MIN_SCORE = 0.36

# One relevant phrase in a long passage barely moves its score, so passages are
# scored in overlapping stretches of words. The whole passage is still shown.
STRETCH_WORDS = 24
STRETCH_STEP = 12

BULLETS = "•●■▪◦"

# Over-the-counter labels use these standard phrases to start each warning. openFDA
# drops most bullet marks, so the phrases are the only reliable place to split.
OTC_LEAD_IN = re.compile(
    r"Do not use(?: if)?"
    r"|Ask a doctor or pharmacist before use(?: if)?"
    r"|Ask a doctor before use(?: if)?"
    r"|When using this product"
    r"|Stop use and ask a doctor(?: if)?"
    r"|If pregnant or breast-feeding"
    r"|Keep out of reach of children"
    r"|[A-Z][a-z]+(?: [a-z]+){0,4} (?:alert|warning) ?:"
)
OTC_WARNING_FIELDS = {
    "do_not_use",
    "stop_use",
    "ask_doctor",
    "ask_doctor_or_pharmacist",
    "when_using",
    "pregnancy_or_breast_feeding",
}

# A sentence end, with any "( 5.1 )" reference after it, then a likely new start.
SENTENCE_END = re.compile(
    r"[.!?][\"”')\]]*(?:\s*\(\s*\d[\d., ]*\))*+\s+"
    r"(?=[A-Z(\[\"“]|\d+(?:\.\d+)*\s+[A-Z])"
)
ABBREVIATION = re.compile(r"(?:\b(?:e\.g|i\.e|vs|Dr|St|No|Fig|al|approx|U\.S))\.$")
COLON_LEAD_IN = re.compile(r"(?:\S+\s+){0,30}?\S*:(?=\s)")


class Passage(NamedTuple):
    fields: tuple[str, ...]  # every field that contains this passage
    lead_in: str  # repeated from the source when a long passage is divided, else ""
    text: str  # exact source text

    @property
    def full_text(self) -> str:
        return f"{self.lead_in} {self.text}" if self.lead_in else self.text


class Index(NamedTuple):
    """A label's passages, ready to search."""

    passages: list[Passage]
    vectors: np.ndarray  # one row per passage or stretch
    owners: np.ndarray  # for each row, the position of its passage


class Match(NamedTuple):
    passage: Passage
    score: float


class MiniLM:
    """The real model. Tests use a fake with the same two methods."""

    def __init__(self):
        # Imported here because it is slow, and only needed for a question.
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(
            MODEL_NAME, revision=MODEL_REVISION, device="cpu"
        )

    def count_pieces(self, texts: list[str]) -> list[int]:
        """Count word pieces, not including the two the model adds."""
        encoded = self._model.tokenizer(
            texts, add_special_tokens=False, truncation=False, verbose=False
        )
        return [len(ids) for ids in encoded["input_ids"]]

    def encode(self, texts: list[str]) -> np.ndarray:
        """Return one vector of length 1 per text."""
        return self._model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False
        )


def _split_at(text: str, positions: list[int]) -> list[str]:
    edges = [0, *positions, len(text)]
    return [text[a:b] for a, b in zip(edges, edges[1:]) if text[a:b].strip()]


def _first_bullet(text: str) -> int:
    return next((i for i, char in enumerate(text) if char in BULLETS), -1)


def _split_sentences(text: str) -> list[str]:
    """Split at sentence ends, keeping bullets with their lead-in."""
    ends = [
        match.end()
        for match in SENTENCE_END.finditer(text)
        if not ABBREVIATION.search(text[: match.start() + 1])
    ]
    groups = []
    for sentence in _split_at(text, ends):
        bullet = _first_bullet(sentence)
        # A full sentence, then a bullet: the bullet belongs to the list before it.
        continues_list = (
            bullet >= 0
            and sentence[:bullet].rstrip().endswith((".", "!", "?", ")"))
            or bullet == 0
        )
        if groups and continues_list and _first_bullet(groups[-1]) >= 0:
            groups[-1] += sentence
        else:
            groups.append(sentence)
    return groups


def _split_field(name: str, text: str, is_otc: bool) -> list[str]:
    """Split one field item into passages. Joined back together, they equal text."""
    if name in OTC_WARNING_FIELDS:
        return [text]  # one lead-in and its conditions
    if name == "warnings" and is_otc:
        starts = [match.start() for match in OTC_LEAD_IN.finditer(text)]
        parts = _split_at(text, [start for start in starts if start > 0])
        return [
            piece
            for part in parts
            for piece in ([part] if OTC_LEAD_IN.match(part) else _split_sentences(part))
        ]
    return _split_sentences(text)


def _find_lead_in(text: str) -> str:
    """Return the words that introduce a list, or "" if there are none."""
    bullet = _first_bullet(text)
    if bullet >= 0:
        return text[:bullet].strip()
    match = OTC_LEAD_IN.match(text) or COLON_LEAD_IN.match(text)
    return match.group().strip() if match else ""


def _divide(text: str, limit: int, model) -> list[str]:
    """Divide text into parts of at most limit pieces, at bullets if possible."""
    units = re.split(f"(?=[{BULLETS}])", text)
    for smaller in (lambda unit: re.findall(r"\s*\S+\s*", unit), list):
        counts = model.count_pieces(units)
        units = [
            part
            for unit, count in zip(units, counts)
            for part in ([unit] if count <= limit else smaller(unit))
        ]

    parts, size = [""], 0
    for unit, count in zip(units, model.count_pieces(units)):
        if size + count > limit:
            parts.append("")
            size = 0
        parts[-1] += unit
        size += count
    return [part.strip() for part in parts if part.strip()]


def split_label(record: dict, model) -> list[Passage]:
    """Split a label into passages that each fit the model."""
    product_types = (record.get("openfda") or {}).get("product_type") or []
    is_otc = any("OTC" in product_type for product_type in product_types)

    pieces = []
    for section in get_sections(record):
        for field in section.fields:
            for item in field.items:
                for text in _split_field(field.name, item, is_otc):
                    # A bare title left over from splitting has nothing to find.
                    if text.strip() not in ("Warnings", "Warning"):
                        pieces.append((field.name, text.strip()))

    # Identical passages count once and list every field they came from.
    passages = {}
    counts = model.count_pieces([text for _, text in pieces]) if pieces else []
    for (name, text), count in zip(pieces, counts):
        if count <= MAX_PIECES:
            parts = [("", text)]
        else:
            lead_in = _find_lead_in(text)
            used = model.count_pieces([lead_in])[0] if lead_in else 0
            if used > MAX_LEAD_IN_PIECES:
                lead_in, used = "", 0
            first, *rest = _divide(text, MAX_PIECES - used, model)
            parts = [("", first), *((lead_in, part) for part in rest)]
        for lead_in, part in parts:
            key = " ".join(f"{lead_in} {part}".split())
            fields = passages[key].fields if key in passages else ()
            if name not in fields:
                fields += (name,)
            if key in passages:
                passages[key] = passages[key]._replace(fields=fields)
            else:
                passages[key] = Passage(fields, lead_in, part)
    return list(passages.values())


def build_index(record: dict, model) -> Index:
    """Split a label and embed it. This is the slow step, so cache the result."""
    passages = split_label(record, model)
    texts, owners = [], []
    for position, passage in enumerate(passages):
        words = passage.full_text.split()
        stretches = [passage.full_text]
        if len(words) > STRETCH_WORDS:
            stretches += [
                " ".join(words[start : start + STRETCH_WORDS])
                for start in range(0, len(words) - STRETCH_STEP, STRETCH_STEP)
            ]
        texts += stretches
        owners += [position] * len(stretches)
    vectors = model.encode(texts) if texts else np.empty((0, 0))
    return Index(passages, vectors, np.array(owners, dtype=int))


def find_matches(
    question: str,
    index: Index,
    model,
    top_k: int = TOP_K,
    min_score: float = MIN_SCORE,
) -> list[Match]:
    """Return the closest passages, best first. Empty if none reach min_score."""
    question = question.strip()
    if not question:
        raise ValueError("Enter a question.")
    if model.count_pieces([question])[0] > MAX_PIECES:
        raise ValueError("This question is too long. Shorten it and try again.")
    if not index.passages:
        return []

    # The vectors have length 1, so this product is the cosine similarity.
    similarities = index.vectors @ model.encode([question])[0]
    # A passage scores as well as its best stretch.
    scores = np.full(len(index.passages), -1.0)
    np.maximum.at(scores, index.owners, similarities)
    best = np.argsort(-scores, kind="stable")[:top_k]
    return [
        Match(index.passages[i], float(scores[i]))
        for i in best
        if scores[i] >= min_score
    ]
