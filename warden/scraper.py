"""
scraper.py
Fetches and extracts text from a page. Built to be a respectful citizen of
the web: it checks robots.txt before fetching, identifies itself with a
real User-Agent, retries with backoff instead of hammering a server, and
never attempts to bypass logins, paywalls, or CAPTCHAs.

Warden is built for monitoring pages you are authorized to monitor
(your own sites, a vendor's public docs, public advisories, etc.) — not
for scraping personal data or restricted content.
"""

from __future__ import annotations

import time
import urllib.robotparser
from dataclasses import dataclass
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = "WardenMonitor/1.0 (+https://example.invalid/warden-bot; respectful page-change monitor)"
DEFAULT_TIMEOUT = 12
MAX_RETRIES = 3
BACKOFF_SECONDS = 2


class ScraperError(Exception):
    pass


class RobotsDisallowedError(ScraperError):
    pass


@dataclass
class FetchResult:
    url: str
    text: str
    status_code: int


def _robots_allows(url: str, user_agent: str = USER_AGENT) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.set_url(robots_url)
        rp.read()
    except Exception:
        # If robots.txt is unreachable, default to allowing — most sites
        # without a robots.txt don't intend to block respectful monitoring.
        return True
    return rp.can_fetch(user_agent, url)


def fetch(
    url: str,
    selector: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = MAX_RETRIES,
    ignore_robots: bool = False,
) -> FetchResult:
    """
    Fetch `url`, optionally narrow to a CSS `selector`, and return clean text.
    Raises RobotsDisallowedError if the site's robots.txt disallows fetching
    (unless ignore_robots=True), and ScraperError for network/parse failures.
    """
    if not ignore_robots and not _robots_allows(url):
        raise RobotsDisallowedError(
            f"robots.txt disallows fetching {url}. Skipping out of respect for the "
            f"site's policy. Pass --ignore-robots only if you have explicit permission."
        )

    headers = {"User-Agent": USER_AGENT}
    last_exc: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            # Strip noise that causes false-positive "changes" on every run.
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()

            target = soup.select_one(selector) if selector else soup.body or soup
            text = target.get_text(separator="\n", strip=True) if target else ""

            return FetchResult(url=url, text=text, status_code=resp.status_code)

        except requests.RequestException as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(BACKOFF_SECONDS * attempt)
            continue

    raise ScraperError(f"Failed to fetch {url} after {retries} attempts: {last_exc}")
