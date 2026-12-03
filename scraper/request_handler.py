import ipaddress
import socket
import time
from typing import Any, Dict, List, Tuple
from urllib.parse import urljoin, urlparse

import requests

MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB safety limit
DEFAULT_TIMEOUT = 10
MAX_REDIRECTS = 5
USER_AGENT = "SCRAPIFY/1.0 (+https://scrapify.local; Educational Python Scraper)"

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "0.0.0.0",
}

_HTTP_ERROR_MESSAGES = {
    403: "Access forbidden (HTTP 403). The target website blocks automated requests.",
    404: "Page not found (HTTP 404). Please verify the URL.",
    429: "Rate limited (HTTP 429). Too many requests sent to the target website.",
    500: "Target server error (HTTP 500). Please try again later.",
    502: "Bad gateway (HTTP 502) from target server.",
    503: "Service unavailable (HTTP 503) on target server.",
}


def _is_ip_blocked(ip_str: str) -> bool:
    """Return True if the IP address is private, loopback, link-local, or reserved."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_public_url(url: str) -> Tuple[bool, str]:
    """Validate URL format, scheme, and ensure it does not target internal networks."""
    if not url or not isinstance(url, str):
        return False, "URL is required."

    cleaned = url.strip()
    if len(cleaned) > 2048:
        return False, "URL exceeds maximum allowed length (2048 characters)."

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        return False, "Only HTTP and HTTPS URLs are permitted."

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        return False, "URL must include a valid domain name."

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        return False, "Access to localhost or internal network addresses is blocked."

    # Check if hostname is a literal IP
    try:
        ipaddress.ip_address(hostname)
        if _is_ip_blocked(hostname):
            return False, "Access to private or reserved IP addresses is blocked."
        return True, ""
    except ValueError:
        pass

    # Resolve DNS and verify all resolved IPs are public
    try:
        addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror:
        return False, f"Could not resolve domain: {hostname}"

    if not addr_info:
        return False, f"No DNS records found for domain: {hostname}"

    for entry in addr_info:
        resolved_ip = entry[4][0]
        if _is_ip_blocked(resolved_ip):
            return False, "Target domain resolves to a private or internal IP address."

    return True, ""


def fetch_url(url: str, timeout: int = DEFAULT_TIMEOUT) -> Dict[str, Any]:
    """Fetch a public URL safely with SSRF checks, redirect validation, and size limits."""
    stages: List[Dict[str, str]] = []
    valid, err = validate_public_url(url)
    if not valid:
        stages.append({"stage": "Validating URL", "status": "failed", "detail": err})
        return {
            "ok": False,
            "status_code": None,
            "elapsed_ms": 0,
            "html": "",
            "final_url": url,
            "error": err,
            "stages": stages,
        }

    stages.append({"stage": "Validating URL", "status": "done", "detail": "Public HTTP/HTTPS URL verified"})
    current_url = url.strip()
    start_time = time.perf_counter()

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        stages.append({"stage": "Sending HTTP request", "status": "done", "detail": f"GET {current_url}"})
        response = None
        for _ in range(MAX_REDIRECTS + 1):
            response = requests.get(
                current_url,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
                stream=True,
            )
            if response.is_redirect or response.is_permanent_redirect:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    break
                next_url = urljoin(current_url, location)
                ok_redirect, redir_err = validate_public_url(next_url)
                if not ok_redirect:
                    elapsed_ms = int((time.perf_counter() - start_time) * 1000)
                    return {
                        "ok": False,
                        "status_code": response.status_code,
                        "elapsed_ms": elapsed_ms,
                        "html": "",
                        "final_url": current_url,
                        "error": f"Blocked unsafe redirect: {redir_err}",
                        "stages": stages,
                    }
                current_url = next_url
                continue
            break

        if response is None:
            raise requests.RequestException("No response received.")

        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        status_code = response.status_code

        if status_code >= 400:
            response.close()
            msg = _HTTP_ERROR_MESSAGES.get(status_code, f"HTTP error {status_code} returned by server.")
            stages.append({"stage": "Receiving webpage", "status": "failed", "detail": msg})
            return {
                "ok": False,
                "status_code": status_code,
                "elapsed_ms": elapsed_ms,
                "html": "",
                "final_url": current_url,
                "error": msg,
                "stages": stages,
            }

        chunks: List[bytes] = []
        total_bytes = 0
        for chunk in response.iter_content(chunk_size=16384):
            if chunk:
                total_bytes += len(chunk)
                if total_bytes > MAX_RESPONSE_BYTES:
                    response.close()
                    return {
                        "ok": False,
                        "status_code": status_code,
                        "elapsed_ms": elapsed_ms,
                        "html": "",
                        "final_url": current_url,
                        "error": "Response exceeded maximum allowed size (5 MB).",
                        "stages": stages,
                    }
                chunks.append(chunk)

        encoding = response.encoding or response.apparent_encoding or "utf-8"
        raw_bytes = b"".join(chunks)
        html_text = raw_bytes.decode(encoding, errors="replace")
        response.close()

        stages.append(
            {"stage": "Receiving webpage", "status": "done", "detail": f"HTTP {status_code} ({total_bytes} bytes)"}
        )
        return {
            "ok": True,
            "status_code": status_code,
            "elapsed_ms": elapsed_ms,
            "html": html_text,
            "final_url": current_url,
            "error": None,
            "stages": stages,
        }

    except requests.Timeout:
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        return {
            "ok": False,
            "status_code": None,
            "elapsed_ms": elapsed_ms,
            "html": "",
            "final_url": current_url,
            "error": f"Request timed out after {timeout} seconds.",
            "stages": stages,
        }
    except requests.ConnectionError:
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        return {
            "ok": False,
            "status_code": None,
            "elapsed_ms": elapsed_ms,
            "html": "",
            "final_url": current_url,
            "error": "Connection error: unable to reach the target website.",
            "stages": stages,
        }
    except requests.RequestException as exc:
        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        return {
            "ok": False,
            "status_code": None,
            "elapsed_ms": elapsed_ms,
            "html": "",
            "final_url": current_url,
            "error": f"Request failed: {str(exc)}",
            "stages": stages,
        }
