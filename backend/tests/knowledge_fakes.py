"""Fakes for the knowledge-base tests: an embedder, a clock, and a fake set of web sites.

None of them touch the network or load a model, so the tests run in milliseconds and
always give the same result.
"""

import hashlib
import math
from dataclasses import dataclass, field

import httpx

FAKE_USER_AGENT = "KirjeTestBot/0.1 (tests)"
EMBEDDING_DIMENSIONS = 16


class FakeEmbedder:
    """Bag-of-words vectors: each word adds 1 to one of 16 dimensions (picked by its hash).

    Texts that share words point in similar directions, which is enough to test that the
    search code ranks by similarity. Tokens are counted as words.
    """

    def __init__(self, model_name: str = "fake-embedding-model", max_tokens: int = 512) -> None:
        """Record every call so tests can check what was embedded."""
        self._model_name = model_name
        self._max_tokens = max_tokens
        self.embedded_passages: list[str] = []
        self.embedded_queries: list[str] = []

    @property
    def model_name(self) -> str:
        """The fake model ID."""
        return self._model_name

    @property
    def fingerprint(self) -> str:
        """Only the model name: the fake has no prefixes."""
        return self._model_name

    @property
    def max_tokens(self) -> int:
        """The configured token limit."""
        return self._max_tokens

    def embed_query(self, query: str) -> list[float]:
        """A bag-of-words vector for the query."""
        self.embedded_queries.append(query)
        return bag_of_words_vector(query)

    def embed_passages(self, passages: list[str]) -> list[list[float]]:
        """A bag-of-words vector per passage."""
        self.embedded_passages.extend(passages)
        return [bag_of_words_vector(passage) for passage in passages]

    def count_passage_tokens(self, passage: str) -> int:
        """Words stand in for tokens."""
        return len(passage.split())


def bag_of_words_vector(text: str) -> list[float]:
    """A normalised 16-dimensional word-count vector for `text`."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in text.lower().split():
        digest = hashlib.sha256(word.strip(".,:;!?").encode("utf-8")).digest()
        vector[digest[0] % EMBEDDING_DIMENSIONS] += 1.0
    length = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / length for value in vector]


@dataclass
class FakeClock:
    """A clock that only moves when the code under test sleeps."""

    now: float = 1000.0
    sleeps: list[float] = field(default_factory=list)

    def time(self) -> float:
        """The current fake time."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Record the sleep and move the clock forward, without waiting."""
        self.sleeps.append(seconds)
        self.now += seconds


@dataclass
class FakeWeb:
    """Answers HTTP requests from a dict of URL -> response, and records every request."""

    responses: dict[str, httpx.Response] = field(default_factory=dict)
    requests: list[httpx.Request] = field(default_factory=list)

    def add_page(self, url: str, html: str) -> None:
        """Serve `html` at `url` as a normal HTML page."""
        self.responses[url] = httpx.Response(
            200, text=html, headers={"content-type": "text/html; charset=utf-8"}
        )

    def add_robots(self, site: str, robots_txt: str) -> None:
        """Serve a robots.txt for `site` ('https://host')."""
        self.responses[f"{site}/robots.txt"] = httpx.Response(200, text=robots_txt)

    def handler(self, request: httpx.Request) -> httpx.Response:
        """The MockTransport handler: unknown URLs get a 404."""
        self.requests.append(request)
        return self.responses.get(str(request.url), httpx.Response(404))

    def client(self) -> httpx.Client:
        """A client whose requests go to this fake web, following redirects like production."""
        return httpx.Client(transport=httpx.MockTransport(self.handler), follow_redirects=True)

    def requested_urls(self) -> list[str]:
        """Every URL requested, in order."""
        return [str(request.url) for request in self.requests]


def page_html(title: str, body: str, *, content_tag: str = "main") -> str:
    """A minimal HTML page with `body` inside the content element."""
    return (
        f"<html><head><title>{title} - site</title></head><body>"
        f"<nav><a href='/'>Home</a></nav><{content_tag}><h1>{title}</h1>{body}</{content_tag}>"
        "<footer>Footer text</footer></body></html>"
    )
