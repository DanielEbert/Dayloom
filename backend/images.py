import ipaddress
import logging
import socket
import time

import httpx2
from starlette.exceptions import HTTPException

from ai import call

SEARCH_URL = "https://google.serper.dev/images"
MAX_BYTES = 25 * 1024 * 1024
MAX_SECONDS = 30
MAX_REDIRECTS = 5
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ImageImporter/1.0)",
    "Accept": "image/webp,image/png,image/jpeg,*/*;q=0.5",
    # Compressed responses could expand past the size limit.
    "Accept-Encoding": "identity",
}
log = logging.getLogger("uvicorn.error")


def is_web_url(value):
    if not isinstance(value, str) or len(value) > 4000:
        return False
    try:
        url = httpx2.URL(value)
    except httpx2.InvalidURL:
        return False
    return url.scheme in {"http", "https"} and bool(url.host)


def search_images(query: str, page: int):
    failed = "Couldn’t search for images. Please try again."
    result = call("Serper", "SERPER_API_KEY", SEARCH_URL, lambda key: {"X-API-KEY": key},
                  {"q": query, "page": page}, failed, denied=(401, 403))
    try:
        images = {}
        for item in result["images"]:
            url, thumbnail, source = (item.get(name) for name in ("imageUrl", "thumbnailUrl", "link"))
            if all(map(is_web_url, (url, thumbnail, source))):
                images.setdefault(url, {
                    "url": url, "thumbnail": thumbnail, "source": source,
                    "title": str(item.get("title") or ""),
                    "site": str(item.get("domain") or httpx2.URL(source).host),
                })
        return list(images.values())
    except (KeyError, TypeError, AttributeError) as error:
        log.warning("Unexpected image results: %r", error)
        raise HTTPException(502, failed)


def public_address(url: httpx2.URL):
    """Resolve a URL's host, refusing anything that could reach this machine or its network."""
    if url.scheme not in {"http", "https"} or not url.host or url.port is not None:
        raise ValueError("Only http(s) URLs on default ports are allowed")
    host = url.raw_host.decode("ascii")
    found = {info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    addresses = sorted(map(ipaddress.ip_address, found), key=lambda address: (address.version, address))
    for address in addresses:
        address = getattr(address, "ipv4_mapped", None) or address
        if not address.is_global or address.is_multicast:
            raise ValueError("Address is not public")
    return str(addresses[0])


def download(address: str) -> bytes:
    deadline = time.monotonic() + MAX_SECONDS
    try:
        url = httpx2.URL(address)
        for _ in range(MAX_REDIRECTS + 1):
            # Connect to the address that was checked, so a second DNS lookup can't return another one.
            pinned = url.copy_with(host=public_address(url))
            with (
                httpx2.Client(timeout=10, trust_env=False, follow_redirects=False) as client,
                client.stream("GET", pinned, headers={**HEADERS, "Host": url.netloc.decode("ascii")},
                              extensions={"sni_hostname": url.raw_host.decode("ascii")}) as response,
            ):
                if response.has_redirect_location:
                    url = url.join(response.headers["location"])
                    continue
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES or time.monotonic() > deadline:
                        raise ValueError("Image is too large or slow")
                return bytes(data)
        raise ValueError("Too many redirects")
    except (httpx2.HTTPError, httpx2.InvalidURL, OSError, ValueError) as error:
        log.warning("Image download failed: %r", error)
        raise HTTPException(502, "Couldn’t get this image. Please try another one.")
