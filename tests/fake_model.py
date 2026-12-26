"""A stand-in for the real model, so tests need no download or network."""

import re

import numpy as np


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
