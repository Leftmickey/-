from __future__ import annotations

import select
import socket
import struct
from threading import Event
from typing import Any

from app.models import NetworkAdapter
from app.avoip import parse_sdp

SAP_GROUPS = ("224.2.127.254", "239.255.255.255")
SAP_PORT = 9875


def parse_sap_packet(data: bytes, src_ip: str) -> dict[str, Any] | None:
    if len(data) < 8:
        return None
    # RFC 2974: 第一個位元組含版本與旗標
    b0 = data[0]
    version = (b0 >> 5) & 0x07
    if version not in (0, 1):
        # 有些實作直接送 SDP
        if data.lstrip().startswith(b"v="):
            sdp = data.decode("utf-8", "replace")
            return {
                "ip": src_ip,
                "sdp": sdp,
                "parsed": parse_sdp(sdp),
                "source": "SAP",
            }
        return None
    auth_len = data[1]
    header_len = 4 + 4 + auth_len * 4
    if len(data) < header_len:
        return None
    payload = data[header_len:]
    # 可能有 MIME 標頭
    text = payload.decode("utf-8", "replace")
    if "v=" in text:
        sdp = text[text.find("v=") :]
    else:
        sdp = text
    if not sdp.strip():
        return None
    return {
        "ip": src_ip,
        "sdp": sdp,
        "parsed": parse_sdp(sdp),
        "source": "SAP",
    }


def sap_discover(
    adapter: NetworkAdapter,
    timeout: float = 3.0,
    cancel: Event | None = None,
    on_status=None,
) -> list[dict[str, Any]]:
    """監聽 AES67 / Ravenna 常用的 SAP（Session Announcement Protocol）群播。"""
    cancel = cancel or Event()
    if on_status:
        on_status("正在監聽 AES67 SAP 工作階段公告…")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except (OSError, AttributeError):
            pass
        sock.setblocking(False)
        try:
            sock.bind(("", SAP_PORT))
        except OSError:
            try:
                sock.bind((adapter.ipv4 or "0.0.0.0", SAP_PORT))
            except OSError:
                return []
        iface = socket.inet_aton(adapter.ipv4) if adapter.ipv4 else socket.inet_aton("0.0.0.0")
        for group in SAP_GROUPS:
            try:
                mreq = struct.pack("4s4s", socket.inet_aton(group), iface)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            except OSError:
                continue

        remaining = timeout
        while remaining > 0 and not cancel.is_set():
            step = min(0.3, remaining)
            ready, _, _ = select.select([sock], [], [], step)
            remaining -= step
            if not ready:
                continue
            try:
                data, addr = sock.recvfrom(16384)
            except OSError:
                continue
            rec = parse_sap_packet(data, addr[0])
            if not rec:
                continue
            key = rec.get("sdp", "")[:180]
            if key in seen:
                continue
            seen.add(key)
            results.append(rec)
    finally:
        sock.close()
    return results
