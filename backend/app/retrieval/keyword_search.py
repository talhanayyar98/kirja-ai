"""Postgres full-text search with the finnish and english text-search configs.

Finds chunks that contain the question's words, after stemming, so "jäännösveroa" in a
question matches "jäännösveron" in a page. It catches exact terms that embeddings can
blur: reference names such as "MyTax", form names, and Finnish legal terms.

A question is turned into an OR query: a chunk needs to contain any one of the words,
and ts_rank_cd ranks chunks with more (and closer) matches higher. With AND, which is
websearch_to_tsquery's default, a natural question such as "when do I have to pay my
back tax" would only match chunks that contain every word, and usually none does.
"""

import re

from app.knowledge.repository import ChunkHit, Connection, keyword_chunks

# Letters, digits and the hyphen in compounds such as "e-lasku". Everything else
# (quotes, minus signs, punctuation) is dropped, because websearch_to_tsquery gives
# some of those characters a meaning (phrase, NOT).
_WORD = re.compile(r"\w+(?:-\w+)*")

# websearch_to_tsquery reads this word as the OR operator.
_OR = " or "


def keyword_search(connection: Connection, query: str, limit: int) -> list[ChunkHit]:
    """The `limit` best keyword matches for `query`, best first. No words: no results."""
    websearch_query = or_query(query)
    if not websearch_query:
        return []
    return keyword_chunks(connection, websearch_query, limit)


def or_query(query: str) -> str:
    """'When is the due date?' -> 'When or is or the or due or date'.

    Stop words ("is", "the", "ja") are left in: each text-search config removes its own
    language's stop words when it parses the query.
    """
    words = [word for word in _WORD.findall(query) if word.lower() != _OR.strip()]
    return _OR.join(words)
