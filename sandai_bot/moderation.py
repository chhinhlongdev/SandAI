from __future__ import annotations

import re
from urllib.parse import urlparse

ALLOWED_DOMAINS = {
    "github.com",
    "www.github.com",
    "youtube.com",
    "www.youtube.com",
    "youtu.be",
}

LINK_RE = re.compile(r"(https?://[^\s]+|www\.[^\s]+)", re.IGNORECASE)
SCAM_RE = re.compile(
    r"\b(airdrop|giveaway|seed phrase|wallet verify|double your|free crypto|usdt|btc|eth|"
    r"investment|guaranteed profit|claim reward|connect wallet)\b",
    re.IGNORECASE,
)
HELPFUL_RE = re.compile(
    r"(ដោះស្រាយ|ជួយ|solution|fix|example|ឧទាហរណ៍|code|github|pull request|api|deploy)",
    re.IGNORECASE,
)


def extract_links(text: str) -> list[str]:
    return [match.group(0).rstrip(").,]") for match in LINK_RE.finditer(text)]


def _host_from_url(url: str) -> str:
    value = url if url.startswith(("http://", "https://")) else f"https://{url}"
    return (urlparse(value).hostname or "").lower()


def is_allowed_link(url: str, allowed_url_or_domain: str) -> bool:
    host = _host_from_url(url)
    official_domain = _host_from_url(allowed_url_or_domain) if "://" in allowed_url_or_domain else allowed_url_or_domain.lower()
    return (
        host == official_domain
        or host.endswith(f".{official_domain}")
        or host in ALLOWED_DOMAINS
    )


def should_delete_message(text: str, allowed_url_or_domain: str) -> bool:
    links = extract_links(text)
    has_bad_link = any(not is_allowed_link(link, allowed_url_or_domain) for link in links)
    return has_bad_link or bool(SCAM_RE.search(text))


def looks_helpful(text: str) -> bool:
    return len(text) >= 40 and bool(HELPFUL_RE.search(text))


def looks_like_faq(text: str) -> str | None:
    lower = text.lower()
    if "install" in lower or "ដំឡើង" in text or "setup" in lower:
        return "setup"
    if "api key" in lower or "token" in lower or "កូនសោ" in text:
        return "api_key"
    if "deploy" in lower or "បង្ហោះ" in text:
        return "deploy"
    return None
