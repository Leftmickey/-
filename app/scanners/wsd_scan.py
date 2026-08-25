from __future__ import annotations

import select
import socket
from threading import Event
from typing import Any

from app.models import NetworkAdapter

WSD_ADDR = "239.255.255.250"
WSD_PORT = 3702
PROBE = """<?xml version="1.0" encoding="utf-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
            xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
            xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
            xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
  <e:Header>
    <w:MessageID>uuid:1c0e6226-786c-4c51-8dd5-0ee0c0c0c0c0</w:MessageID>
    <w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
    <w:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>
  </e:Header>
  <e:Body>
    <d:Probe>
      <d:Types>dn:NetworkVideoTransmitter</d:Types>
    </d:Probe>
  </e:Body>
</e:Envelope>
"""


def parse_wsd_response(data: bytes, src_ip: str) -> dict[str, Any] | None:
    try:
        text = data.decode("utf-8", "replace")
    except Exception:
        return None
    lower = text.lower()
    if "probe" not in lower and "onvif" not in lower and "endpointreference" not in lower:
        return None
    kinds = []
    if "networkvideotransmitter" in lower or "onvif" in lower:
        kinds.append("ONVIF")
    if "networkvideodisplay" in lower:
        kinds.append("ONVIF Display")
    return {
        "ip": src_ip,
        "kinds": kinds or ["WS-Discovery"],
        "snippet": text[:400],
        "source": "WS-Discovery",
    }


def wsd_discover(
    adapter: NetworkAdapter,
    timeout: float = 2.5,
    cancel: Event | None = None,
    on_status=None,
) -> list[dict[str, Any]]:
    cancel = cancel or Event()
    if on_status:
        on_status("正在以 WS-Discovery 搜尋 ONVIF 攝影機…")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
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
            sock.sendto(PROBE.encode("utf-8"), (WSD_ADDR, WSD_PORT))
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
                data, addr = sock.recvfrom(16384)
            except OSError:
                continue
            rec = parse_wsd_response(data, addr[0])
            if not rec:
                continue
            if rec["ip"] in seen:
                continue
            seen.add(rec["ip"])
            results.append(rec)
    finally:
        sock.close()
    return results
