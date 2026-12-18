"""
EdgeMind NPU - Update checker
Asks the GitHub Releases API whether a newer version exists. It only reads
public release metadata (no personal data is sent) and never installs
anything: the user is pointed to the release page.
"""

import logging
import re
from dataclasses import dataclass
from typing import Optional, Tuple

import requests

from src.config import APP_NAME, APP_VERSION, GITHUB_LATEST_API, GITHUB_RELEASES_URL

logger = logging.getLogger(__name__)


@dataclass
class UpdateInfo:
    available: bool
    latest_version: str = ""
    url: str = GITHUB_RELEASES_URL
    notes: str = ""
    error: str = ""


def parse_version(text: str) -> Tuple[int, ...]:
    """'v1.2.3-beta' -> (1, 2, 3). Unparseable input -> (0,)."""
    match = re.search(r"(\d+(?:\.\d+)*)", text or "")
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(candidate: str, current: str = APP_VERSION) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def check_for_update(timeout: float = 8.0) -> UpdateInfo:
    """Blocking call - run it on a worker thread."""
    try:
        resp = requests.get(
            GITHUB_LATEST_API, timeout=timeout,
            headers={"Accept": "application/vnd.github+json",
                     "User-Agent": f"{APP_NAME.replace(' ', '-')}/{APP_VERSION}"})
        if resp.status_code == 404:           # no release published yet
            return UpdateInfo(available=False)
        resp.raise_for_status()
        data = resp.json()
        tag = str(data.get("tag_name", ""))
        if data.get("draft") or data.get("prerelease"):
            return UpdateInfo(available=False)
        return UpdateInfo(
            available=is_newer(tag),
            latest_version=tag.lstrip("vV"),
            url=str(data.get("html_url") or GITHUB_RELEASES_URL),
            notes=str(data.get("body") or ""),
        )
    except Exception as e:
        logger.info(f"Update check failed: {e}")
        return UpdateInfo(available=False, error=str(e))
