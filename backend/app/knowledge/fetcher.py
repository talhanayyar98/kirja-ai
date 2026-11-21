"""Polite fetching: respects robots.txt, rate-limits per site, sends a descriptive user agent.

The rules, and why:
- robots.txt is read once per site before its first page, and a disallowed page is never
  requested. An unreachable robots.txt (server error, network error) means "do not fetch",
  as RFC 9309 section 2.3.1.4 requires; a missing one (404) means everything is allowed.
  401 and 403 are treated as "disallow everything", stricter than RFC 9309 and the same as
  Python's urllib.robotparser, because a site that refuses its robots.txt is unlikely to
  welcome a crawler.
- At least `min_delay_seconds` pass between two requests to the same site, or the site's
  Crawl-delay if that is longer. Requests are sequential; there is no parallel fetching.
- A redirect to another host is an error: sources.yaml lists final URLs, so a cross-host
  redirect means the page moved, and its new home has not had its terms reviewed.
  Known limit: a redirect within the same site is followed by httpx without checking
  robots.txt for the new path. With final URLs in sources.yaml this only happens when a
  site moves a page, and the next review of the list should replace the URL.
- Only HTML is accepted, and only up to MAX_PAGE_BYTES.
"""

import logging
import time
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)

# Guidance pages are tens to a few hundred kilobytes. Anything far larger is not a page
# this project wants, and the cap bounds memory use.
MAX_PAGE_BYTES = 5 * 1024 * 1024


# The rules a site would write to keep every crawler out.
DISALLOW_EVERYTHING = ["User-agent: *", "Disallow: /"]


class FetchError(Exception):
    """A page could not be fetched, or must not be. The message says which and why."""


@dataclass(frozen=True)
class FetchedPage:
    """The HTML of one page and when it was fetched."""

    url: str
    html: str
    fetched_at: datetime


class PoliteFetcher:
    """Fetches pages one at a time, following each site's robots.txt."""

    def __init__(
        self,
        client: httpx.Client,
        user_agent: str,
        min_delay_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Use `client` for all requests. Tests pass a client with a fake transport and a
        fake clock and sleep, so no test waits or touches the network."""
        self._client = client
        self._user_agent = user_agent
        self._min_delay_seconds = min_delay_seconds
        self._clock = clock
        self._sleep = sleep
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._last_request_at: dict[str, float] = {}

    def fetch(self, url: str) -> FetchedPage:
        """Fetch one page. Raises FetchError if robots.txt forbids it or the fetch fails."""
        site = _site_of(url)
        rules = self._rules_for(site)
        if not rules.can_fetch(self._user_agent, url):
            raise FetchError(f"robots.txt of {site} does not allow fetching {url}")

        response = self._get(site, url, rules)
        _check_page_response(url, response)
        return FetchedPage(url=url, html=response.text, fetched_at=datetime.now(UTC))

    def _rules_for(self, site: str) -> urllib.robotparser.RobotFileParser:
        """The site's robots.txt rules, fetched on first use and then remembered."""
        if site not in self._robots:
            self._robots[site] = self._fetch_robots(site)
        return self._robots[site]

    def _fetch_robots(self, site: str) -> urllib.robotparser.RobotFileParser:
        """Fetch and parse robots.txt, applying the status-code rules in the docstring."""
        robots_url = f"{site}/robots.txt"
        parser = urllib.robotparser.RobotFileParser(robots_url)
        response = self._get(site, robots_url, rules=None)

        if response.status_code == 200:
            parser.parse(response.text.splitlines())
        elif response.status_code in (401, 403):
            parser.parse(DISALLOW_EVERYTHING)
        elif 400 <= response.status_code < 500:
            # An empty robots.txt: no rules, so everything is allowed.
            parser.parse([])
        else:
            raise FetchError(
                f"robots.txt of {site} answered {response.status_code}; not fetching from it"
            )
        logger.info(
            "Read robots.txt",
            extra={"site": site, "status_code": response.status_code},
        )
        return parser

    def _get(
        self, site: str, url: str, rules: urllib.robotparser.RobotFileParser | None
    ) -> httpx.Response:
        """One GET request, after waiting long enough since the last request to `site`."""
        self._wait_for_turn(site, rules)
        try:
            response = self._client.get(url, headers={"User-Agent": self._user_agent})
        except httpx.HTTPError as error:
            raise FetchError(f"Request to {url} failed: {error}") from error
        finally:
            # Counted even when the request failed: the site may still have seen it.
            self._last_request_at[site] = self._clock()
        _reject_cross_site_redirect(url, response)
        return response

    def _wait_for_turn(self, site: str, rules: urllib.robotparser.RobotFileParser | None) -> None:
        """Sleep until the site's delay has passed since our previous request to it."""
        last = self._last_request_at.get(site)
        if last is None:
            return
        delay = self._delay_for(rules)
        remaining = delay - (self._clock() - last)
        if remaining > 0:
            self._sleep(remaining)

    def _delay_for(self, rules: urllib.robotparser.RobotFileParser | None) -> float:
        """The configured minimum delay, or the site's Crawl-delay if that is longer."""
        crawl_delay = rules.crawl_delay(self._user_agent) if rules is not None else None
        if crawl_delay is None:
            return self._min_delay_seconds
        return max(self._min_delay_seconds, float(crawl_delay))


def _site_of(url: str) -> str:
    """'https://www.vero.fi/en/x' -> 'https://www.vero.fi'. robots.txt and delays are per site."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _reject_cross_site_redirect(requested_url: str, response: httpx.Response) -> None:
    """Raise FetchError if redirects ended on a different host than the one requested."""
    requested_host = urlsplit(requested_url).netloc
    final_host = response.url.host
    if final_host != requested_host:
        raise FetchError(
            f"{requested_url} redirected to another site ({final_host}); "
            "update sources.yaml after reviewing that site"
        )


def _check_page_response(url: str, response: httpx.Response) -> None:
    """Raise FetchError unless the response is a successful HTML page of reasonable size."""
    if response.status_code != 200:
        raise FetchError(f"{url} answered {response.status_code}")
    content_type = response.headers.get("content-type", "")
    if not content_type.startswith("text/html"):
        raise FetchError(f"{url} is not an HTML page (content-type {content_type!r})")
    if len(response.content) > MAX_PAGE_BYTES:
        raise FetchError(f"{url} is larger than {MAX_PAGE_BYTES} bytes")
