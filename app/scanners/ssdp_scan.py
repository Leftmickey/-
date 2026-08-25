from __future__ import annotations

import select
import socket
from threading import Event
from typing import Any

from app.models import NetworkAdapter

SSDP_ADDR = "239.255.255.250"
SSDP_PORT = 1900
MSEARCH = (
    "M-SEARCH * HTTP/1.1\r\n"
    f"HOST: {SSDP_ADDR}:{SSDP_PORT}\r\n"
    'MAN: "ssdp:discover"\r\n'
    "MX: 2\r\n"
    "ST: ssdp:all\r\n"
    "\r\n"
)


def parse_ssdp_response(data: bytes, src_ip: str) -> dict[str, Any] | None:
    try:
        text = data.decode("utf-8", "replace")
    except Exception:
        return None
    if "HTTP" not in text[:20] and "NOTIFY" not in text[:20]:
        return None
    headers: dict[str, str] = {}
    for line in text.split("\r\n"):
        if ":" in line:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
    return {
        "ip": src_ip,
        "location": headers.get("location", ""),
        "server": headers.get("server", ""),
        "st": headers.get("st", ""),
        "usn": headers.get("usn", ""),
        "nt": headers.get("nt", ""),
        "headers": headers,
        "source": "SSDP",
    }


def ssdp_discover(
    adapter: NetworkAdapter,
    timeout: float = 3.0,
    cancel: Event | None = None,
    on_status=None,
) -> list[dict[str, Any]]:
    cancel = cancel or Event()
    if on_status:
        on_status("正在以 SSDP／UPnP 搜尋媒體與攝影機裝置…")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    results: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setblocking(False)
        bind_ip = adapter.ipv4 or "0.0.0.0"
        try:
            sock.bind((bind_ip, 0))
        except OSError:
            sock.bind(("", 0))
        if adapter.ipv4:
            try:
                sock.setsockopt(
                    socket.IPPROTO_IP,
                    socket.IP_MULTICAST_IF,
                    socket.inet_aton(adapter.ipv4),
                )
            except OSError:
                pass
        try:
            sock.sendto(MSEARCH.encode("ascii"), (SSDP_ADDR, SSDP_PORT))
            sock.sendto(MSEARCH.replace("ST: ssdp:all", "ST: upnp:rootdevice").encode("ascii"), (SSDP_ADDR, SSDP_PORT))
            sock.sendto(
                MSEARCH.replace("ST: ssdp:all", "ST: urn:schemas-upnp-org:device:MediaRenderer:1").encode("ascii"),
                (SSDP_ADDR, SSDP_PORT),
            )
            sock.sendto(
                MSEARCH.replace("ST: ssdp:all", "ST: urn:schemas-upnp-org:device:MediaServer:1").encode("ascii"),
                (SSDP_ADDR, SSDP_PORT),
            )
        except OSError:
            return []

        remaining = timeout
        while remaining > 0 and not cancel.is_set():
            step = min(0.3, remaining)
            ready, _, _ = select.select([sock], [], [], step)
            remaining -= step
            if not ready:
                continue
            try:
                data, addr = sock.recvfrom(8192)
            except OSError:
                continue
            rec = parse_ssdp_response(data, addr[0])
            if not rec:
                continue
            key = (rec["ip"], rec.get("usn") or rec.get("location") or rec.get("st"))
            if key in seen:
                continue
            seen.add(key)
            results.append(rec)
    finally:
        sock.close()
    return results
