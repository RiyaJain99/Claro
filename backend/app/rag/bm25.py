"""
BM25 - classic keyword search, the "sparse" half of hybrid retrieval.

WHY NOT VECTORS ALONE?
Embeddings are great at meaning ("unpaid" ~ "overdue") but weak at exact
tokens: invoice numbers, amounts, names, error codes. BM25 nails those.
Hybrid search runs both and merges the rankings, which is what production
RAG systems (and search engines) do.

BM25 score for a term t in chunk d:
    idf(t) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(d) / avg_len))
k1 controls how fast repeated terms stop adding score, b how much long
chunks are penalised.
"""

import math
import re
from collections import Counter
from typing import Dict, List

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "does", "for", "from",
    "has", "have", "how", "i", "in", "is", "it", "its", "me", "my", "of", "on", "or",
    "our", "so", "that", "the", "their", "this", "to", "was", "we", "were", "what",
    "when", "where", "which", "who", "why", "will", "with", "you", "your", "any",
    "there", "they", "them", "can", "about", "still", "much", "many", "get", "got",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")


def stem(word: str) -> str:
    """Very light stemmer so 'capped' matches 'cap' and 'monthly' matches 'month'.
    Not Porter: just common English suffixes, applied the same way to
    questions and emails, which is all keyword matching needs."""
    if not word.isalpha() or len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    for suffix in ("ing", "ly", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "s" and word.endswith(("ss", "us", "is")):
                break
            if suffix == "ly" and (len(word) < 6 or word[-3] in "pli"):
                break                     # reply, supply, family stay whole
            word = word[: -len(suffix)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "aeiouls":
                word = word[:-1]          # capped -> capp -> cap
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]                  # schedule / scheduled -> schedul
    return word


def tokenize(text: str) -> List[str]:
    """Lowercase word and number tokens, stopwords removed, lightly stemmed.
    '1,250.00' stays one token."""
    tokens = []
    for tok in _TOKEN_RE.findall((text or "").lower()):
        if tok in STOPWORDS:
            continue
        tokens.append(stem(tok))
        # Also index the bare digits of formatted numbers: "1,250.00" -> "1250"
        if any(c in tok for c in ",.") and any(c.isdigit() for c in tok):
            tokens.append(tok.replace(",", "").split(".")[0])
    return tokens


class BM25:
    def __init__(self, documents: List[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.doc_tokens = [Counter(tokenize(d)) for d in documents]
        self.doc_len = [sum(c.values()) for c in self.doc_tokens]
        self.avg_len = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0
        df: Dict[str, int] = Counter()
        for counts in self.doc_tokens:
            df.update(counts.keys())
        n = len(documents)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> List[float]:
        q_terms = tokenize(query)
        out = []
        for counts, length in zip(self.doc_tokens, self.doc_len):
            score = 0.0
            for term in q_terms:
                tf = counts.get(term)
                if not tf:
                    continue
                norm = tf + self.k1 * (1 - self.b + self.b * length / (self.avg_len or 1))
                score += self.idf.get(term, 0.0) * tf * (self.k1 + 1) / norm
            out.append(score)
        return out
