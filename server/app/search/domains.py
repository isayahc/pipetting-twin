from urllib.parse import urlparse


APPROVED_PROTOCOL_DOMAINS = [
    "protocols.io",
    "bio-protocol.org",
    "nature.com/nprot",
    "jove.com",
    "openwetware.org",
]


def domain_of(url: str) -> str:
    parsed = urlparse(url)
    return (parsed.netloc or "").lower()


def is_approved_protocol_url(url: str) -> bool:
    if not url:
        return False
    netloc = domain_of(url)
    path = urlparse(url).path or ""
    full = f"{netloc}{path}".lower()
    for entry in APPROVED_PROTOCOL_DOMAINS:
        if entry in full:
            return True
    return False


def filter_approved_urls(urls: list[str]) -> list[str]:
    return [u for u in urls if is_approved_protocol_url(u)]
