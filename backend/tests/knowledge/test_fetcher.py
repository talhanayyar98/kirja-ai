"""Tests for polite fetching: robots.txt, delays, redirects and response checks.

Every request goes to a fake web (httpx.MockTransport) and every wait to a fake clock, so
nothing touches the network and no test sleeps.
"""

import httpx
import pytest

from app.knowledge.fetcher import MAX_PAGE_BYTES, FetchError, PoliteFetcher
from tests.knowledge_fakes import FAKE_USER_AGENT, FakeClock, FakeWeb, page_html

SITE = "https://guidance.example"
PAGE = f"{SITE}/en/tax-card"
OTHER_PAGE = f"{SITE}/en/tax-return"


def make_fetcher(web: FakeWeb, clock: FakeClock, min_delay: float = 5.0) -> PoliteFetcher:
    return PoliteFetcher(
        web.client(),
        user_agent=FAKE_USER_AGENT,
        min_delay_seconds=min_delay,
        clock=clock.time,
        sleep=clock.sleep,
    )


def test_allowed_page_is_fetched_with_the_user_agent() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow: /private/\n")
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))

    page = make_fetcher(web, clock).fetch(PAGE)

    assert page.url == PAGE
    assert "Tax card" in page.html
    assert web.requested_urls() == [f"{SITE}/robots.txt", PAGE]
    assert all(request.headers["user-agent"] == FAKE_USER_AGENT for request in web.requests)


def test_disallowed_page_is_never_requested() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow: /en/\n")
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))

    with pytest.raises(FetchError, match="does not allow"):
        make_fetcher(web, clock).fetch(PAGE)

    assert web.requested_urls() == [f"{SITE}/robots.txt"]


def test_rules_for_our_own_user_agent_apply() -> None:
    web, clock = FakeWeb(), FakeClock()
    # The product token of FAKE_USER_AGENT is "KirjeTestBot".
    web.add_robots(SITE, "User-agent: KirjeTestBot\nDisallow: /\n\nUser-agent: *\nDisallow:\n")
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))

    with pytest.raises(FetchError, match="does not allow"):
        make_fetcher(web, clock).fetch(PAGE)


def test_missing_robots_txt_allows_everything() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))

    page = make_fetcher(web, clock).fetch(PAGE)

    assert page.url == PAGE


@pytest.mark.parametrize("status", [401, 403])
def test_forbidden_robots_txt_disallows_everything(status: int) -> None:
    web, clock = FakeWeb(), FakeClock()
    web.responses[f"{SITE}/robots.txt"] = httpx.Response(status)
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))

    with pytest.raises(FetchError, match="does not allow"):
        make_fetcher(web, clock).fetch(PAGE)


def test_unreachable_robots_txt_stops_fetching_from_the_site() -> None:
    # RFC 9309: a server error on robots.txt means "assume complete disallow".
    web, clock = FakeWeb(), FakeClock()
    web.responses[f"{SITE}/robots.txt"] = httpx.Response(503)
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))

    with pytest.raises(FetchError, match="answered 503"):
        make_fetcher(web, clock).fetch(PAGE)

    assert PAGE not in web.requested_urls()


def test_robots_txt_is_read_once_per_site() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))
    web.add_page(OTHER_PAGE, page_html("Tax return", "<p>Text.</p>"))
    fetcher = make_fetcher(web, clock)

    fetcher.fetch(PAGE)
    fetcher.fetch(OTHER_PAGE)

    assert web.requested_urls().count(f"{SITE}/robots.txt") == 1


def test_requests_to_one_site_are_spaced_by_the_minimum_delay() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))
    web.add_page(OTHER_PAGE, page_html("Tax return", "<p>Text.</p>"))
    fetcher = make_fetcher(web, clock, min_delay=5.0)

    fetcher.fetch(PAGE)
    fetcher.fetch(OTHER_PAGE)

    # robots.txt, then a wait before each of the two pages.
    assert clock.sleeps == [5.0, 5.0]


def test_a_longer_crawl_delay_in_robots_txt_wins() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nCrawl-delay: 12\nDisallow:\n")
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))

    make_fetcher(web, clock, min_delay=5.0).fetch(PAGE)

    assert clock.sleeps == [12.0]


def test_time_already_passed_counts_towards_the_delay() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.add_page(PAGE, page_html("Tax card", "<p>Text.</p>"))
    web.add_page(OTHER_PAGE, page_html("Tax return", "<p>Text.</p>"))
    fetcher = make_fetcher(web, clock, min_delay=5.0)
    fetcher.fetch(PAGE)

    clock.now += 3.0  # e.g. cleaning and embedding the first page took 3 seconds
    fetcher.fetch(OTHER_PAGE)

    assert clock.sleeps == [5.0, 2.0]


def test_different_sites_do_not_wait_for_each_other() -> None:
    web, clock = FakeWeb(), FakeClock()
    other_site = "https://other.example"
    for site in (SITE, other_site):
        web.add_robots(site, "User-agent: *\nDisallow:\n")
        web.add_page(f"{site}/page", page_html("Page", "<p>Text.</p>"))
    fetcher = make_fetcher(web, clock, min_delay=5.0)

    fetcher.fetch(f"{SITE}/page")
    fetcher.fetch(f"{other_site}/page")

    # One wait per site (between its robots.txt and its page), none between the sites.
    assert clock.sleeps == [5.0, 5.0]


def test_redirect_to_another_site_is_rejected() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.responses[PAGE] = httpx.Response(301, headers={"location": "https://moved.example/x"})
    web.add_page("https://moved.example/x", page_html("Moved", "<p>Text.</p>"))

    with pytest.raises(FetchError, match="redirected to another site"):
        make_fetcher(web, clock).fetch(PAGE)


def test_redirect_within_the_site_is_followed() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.responses[PAGE] = httpx.Response(301, headers={"location": f"{SITE}/en/tax-card-new"})
    web.add_page(f"{SITE}/en/tax-card-new", page_html("Tax card", "<p>Text.</p>"))

    page = make_fetcher(web, clock).fetch(PAGE)

    assert "Tax card" in page.html


def test_error_status_is_a_fetch_error() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")

    with pytest.raises(FetchError, match="answered 404"):
        make_fetcher(web, clock).fetch(PAGE)


def test_non_html_response_is_rejected() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.responses[PAGE] = httpx.Response(
        200, content=b"%PDF-1.7", headers={"content-type": "application/pdf"}
    )

    with pytest.raises(FetchError, match="not an HTML page"):
        make_fetcher(web, clock).fetch(PAGE)


def test_oversized_page_is_rejected() -> None:
    web, clock = FakeWeb(), FakeClock()
    web.add_robots(SITE, "User-agent: *\nDisallow:\n")
    web.add_page(PAGE, "x" * (MAX_PAGE_BYTES + 1))

    with pytest.raises(FetchError, match="larger than"):
        make_fetcher(web, clock).fetch(PAGE)


def test_network_failure_is_a_fetch_error() -> None:
    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    clock = FakeClock()
    client = httpx.Client(transport=httpx.MockTransport(failing_handler))
    fetcher = PoliteFetcher(
        client, FAKE_USER_AGENT, min_delay_seconds=5.0, clock=clock.time, sleep=clock.sleep
    )

    with pytest.raises(FetchError, match="failed"):
        fetcher.fetch(PAGE)
