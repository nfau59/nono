"""Language-agnostic full-text helpers on top of SQLite FTS5.

FTS5's default tokenizer keeps a run of Chinese/Japanese/Korean characters as one
giant token, so CJK text is split into overlapping bigrams before indexing and querying.
"""
from __future__ import annotations

import re

_TOKEN = re.compile(r"[a-z0-9_]+|[぀-ヿ㐀-鿿豈-﫿가-힯]+")
_STOP = {"the", "a", "an", "and", "or", "of", "to", "is", "are", "in", "on", "for", "it", "i", "you",
         "me", "my", "what", "how", "do", "does", "can", "please", "我", "你", "的", "了", "吗"}


def terms(text: str) -> list[str]:
    out: list[str] = []
    for m in _TOKEN.finditer((text or "").lower()):
        word = m.group()
        if word[0] > "⿿":
            out.extend([word] if len(word) == 1 else [word[i:i + 2] for i in range(len(word) - 1)])
        else:
            out.append(word)
    return out


def index_text(text: str) -> str:
    return " ".join(terms(text))


def match_query(text: str, limit: int = 24) -> str:
    seen: list[str] = []
    for t in terms(text):
        if t not in _STOP and t not in seen:
            seen.append(t)
    return " OR ".join('"%s"' % t for t in seen[:limit])
