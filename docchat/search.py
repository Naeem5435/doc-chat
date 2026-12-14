"""Hybrid search: BM25 keyword scores and embedding similarity, merged with reciprocal rank fusion.

Keyword search catches exact names, numbers and rare terms; embeddings catch paraphrases.
Fusing the two rankings is more reliable than either alone.
"""
from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

from .config import CANDIDATES, TOP_K

STOP = set("""a an and are as at be by for from has have how i in is it its of on or that the this to was were what
when where which who why will with you your do does did can could should would about into than then there these
those them they we our not no""".split())


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*", text.lower()) if w not in STOP]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.toks = [Counter(tokenize(d)) for d in docs]
        self.lens = np.array([sum(t.values()) for t in self.toks], dtype=np.float32)
        self.avg = float(self.lens.mean()) if len(docs) else 0.0
        df = Counter(w for t in self.toks for w in t)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def scores(self, query: str) -> np.ndarray:
        s = np.zeros(len(self.toks), dtype=np.float32)
        for w in set(tokenize(query)):
            idf = self.idf.get(w)
            if idf is None:
                continue
            for i, t in enumerate(self.toks):
                f = t.get(w)
                if f:
                    s[i] += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg))
        return s


def rrf(rankings: list[list[int]], k: int = 60) -> dict[int, float]:
    """Reciprocal rank fusion: each list adds 1 / (k + rank) to the items it ranks."""
    out: dict[int, float] = {}
    for ranking in rankings:
        for r, i in enumerate(ranking):
            out[i] = out.get(i, 0.0) + 1.0 / (k + r + 1)
    return out


class Retriever:
    def __init__(self, store, embed_fn):
        self.store, self.embed_fn = store, embed_fn
        self._version = -1
        self.chunks: list[dict] = []
        self.vectors = np.zeros((0, 1))
        self.bm25 = BM25([])

    def _refresh(self) -> None:
        if self._version != self.store.version:
            self.chunks, self.vectors = self.store.all_chunks()
            self.bm25 = BM25([c["text"] for c in self.chunks])
            self._version = self.store.version

    def search(self, query: str, k: int = TOP_K, doc_ids: list[str] | None = None,
               mode: str = "hybrid") -> list[dict]:
        """mode is "hybrid" (default), "dense" (embeddings only) or "keyword" (BM25 only)."""
        self._refresh()
        if not self.chunks:
            return []
        allowed = np.array([doc_ids is None or c["doc_id"] in doc_ids for c in self.chunks])
        if not allowed.any():
            return []
        dense = self.vectors @ self.embed_fn([query])[0]
        sparse = self.bm25.scores(query)
        dense[~allowed] = -np.inf
        sparse[~allowed] = -np.inf
        n = int(allowed.sum())
        by_dense = [int(i) for i in np.argsort(-dense)[:min(CANDIDATES, n)]]
        by_sparse = [int(i) for i in np.argsort(-sparse)[:min(CANDIDATES, n)] if sparse[i] > 0]
        lists = {"hybrid": [by_dense, by_sparse], "dense": [by_dense], "keyword": [by_sparse]}[mode]
        fused = sorted(rrf(lists).items(), key=lambda kv: -kv[1])[:k]
        return [{**self.chunks[i], "score": round(s, 4), "similarity": round(float(dense[i]), 3),
                 "keyword": round(float(max(sparse[i], 0)), 2)} for i, s in fused]
