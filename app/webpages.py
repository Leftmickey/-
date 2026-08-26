from __future__ import annotations

from urllib.parse import urlparse, urlunparse

from app.models import NetworkDevice

_HTTP_PORTS: dict[int, str] = {
    80: "http",
    443: "https",
    8000: "http",
    8080: "http",
    8081: "http",
    8443: "https",
    8888: "http",
    3210: "http",
    3211: "http",
}


def normalize_http_url(url: str) -> str:
    """只接受 http／https，拒絕 javascript:、file: 等。"""
    text = (url or "").strip().strip("\"'")
    if not text or "://" not in text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"}:
        return ""
    if not parsed.netloc:
        return ""
    path = parsed.path or "/"
    return urlunparse((parsed.scheme, parsed.netloc, path, parsed.params, parsed.query, ""))


def _host_url(scheme: str, ip: str, port: int) -> str:
    if not ip:
        return ""
    if (scheme == "http" and port in (80, 0)) or (scheme == "https" and port in (443, 0)):
        return f"{scheme}://{ip}/"
    return f"{scheme}://{ip}:{port}/"


def web_urls_for_device(device: NetworkDevice) -> list[str]:
    """依 SSDP／NMOS／mDNS／HTTP 埠彙整可在瀏覽器開啟的網址。"""
    found: list[str] = []

    def add(url: str) -> None:
        normalized = normalize_http_url(url)
        if normalized and normalized not in found:
            found.append(normalized)

    for rec in device.ssdp:
        add(str(rec.get("location") or ""))
        headers = rec.get("headers") or {}
        if isinstance(headers, dict):
            add(str(headers.get("location") or ""))

    add(str(device.nmos.get("href") or ""))
    add(str(device.av.nmos_href or ""))

    for rec in device.mdns:
        service = str(rec.get("type") or rec.get("service_type") or "").lower()
        port = int(rec.get("port") or 0)
        ips = [str(x) for x in (rec.get("ip_list") or []) if x] or ([device.ip] if device.ip else [])
        scheme = ""
        if "_https._tcp" in service:
            scheme = "https"
        elif "_http._tcp" in service or "_nmos" in service:
            scheme = "http"
        if scheme:
            for ip in ips:
                add(_host_url(scheme, ip, port))

    if device.ip:
        preferred_ports = [80, 443, 8080, 8000, 8888, 8443, 3211, 3210, 8081]
        ordered = [p for p in preferred_ports if p in device.open_ports]
        ordered.extend(p for p in device.open_ports if p in _HTTP_PORTS and p not in ordered)
        for port in ordered:
            add(_host_url(_HTTP_PORTS[port], device.ip, port))
        if not found:
            add(_host_url("http", device.ip, 80))

    return found


def preferred_web_url(device: NetworkDevice) -> str:
    urls = web_urls_for_device(device)
    return urls[0] if urls else ""
