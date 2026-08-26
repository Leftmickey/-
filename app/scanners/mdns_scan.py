from __future__ import annotations

import socket
from threading import Event
from typing import Any

from app.models import NetworkAdapter

try:
    from zeroconf import ServiceBrowser, ServiceListener, Zeroconf
except ImportError:  # pragma: no cover
    ServiceBrowser = None  # type: ignore
    ServiceListener = object  # type: ignore
    Zeroconf = None  # type: ignore


# 主動瀏覽的 AV / 常見服務（再加上 _services._dns-sd._udp 列舉）
BROWSE_TYPES = [
    "_services._dns-sd._udp.local.",
    "_ndi._tcp.local.",
    "_netaudio-arc._udp.local.",
    "_netaudio-cmc._udp.local.",
    "_netaudio-dbc._udp.local.",
    "_netaudio-chan._udp.local.",
    "_ravenna._tcp.local.",
    "_ravenna_session._tcp.local.",
    "_rtsp._tcp.local.",
    "_onvif._tcp.local.",
    "_nmos-node._tcp.local.",
    "_nmos-query._tcp.local.",
    "_nmos-registration._tcp.local.",
    "_qsys._tcp.local.",
    "_airplay._tcp.local.",
    "_raop._tcp.local.",
    "_googlecast._tcp.local.",
    "_http._tcp.local.",
    "_workstation._tcp.local.",
    "_ssh._tcp.local.",
    "_smb._tcp.local.",
    "_printer._tcp.local.",
]


class _Collector(ServiceListener):
    def __init__(self, zc: Any) -> None:
        self.zc = zc
        self.records: list[dict[str, Any]] = []
        self._seen: set[tuple[str, str]] = set()
        self.discovered_types: set[str] = set()

    def add_service(self, zc: Any, service_type: str, name: str) -> None:
        self._capture(service_type, name)

    def update_service(self, zc: Any, service_type: str, name: str) -> None:
        self._capture(service_type, name)

    def remove_service(self, zc: Any, service_type: str, name: str) -> None:
        return

    def _capture(self, service_type: str, name: str) -> None:
        key = (service_type, name)
        if key in self._seen:
            return
        self._seen.add(key)
        if service_type.rstrip(".") == "_services._dns-sd._udp.local":
            self.discovered_types.add(name if name.endswith(".") else name + ".")
            return
        info = None
        try:
            info = self.zc.get_service_info(service_type, name, timeout=1500)
        except Exception:
            info = None
        addrs: list[str] = []
        port = 0
        server = ""
        properties: dict[str, str] = {}
        if info is not None:
            port = int(info.port or 0)
            server = info.server or ""
            try:
                addrs = [socket.inet_ntoa(a) for a in (info.addresses or []) if len(a) == 4]
            except OSError:
                addrs = []
            for pk, pv in (info.properties or {}).items():
                key_s = pk.decode("utf-8", "replace") if isinstance(pk, bytes) else str(pk)
                val_s = pv.decode("utf-8", "replace") if isinstance(pv, bytes) else ("" if pv is None else str(pv))
                properties[key_s] = val_s
        self.records.append(
            {
                "name": name,
                "type": service_type,
                "ip_list": addrs,
                "port": port,
                "server": server,
                "properties": properties,
            }
        )


def mdns_discover(
    adapter: NetworkAdapter,
    timeout: float = 4.0,
    cancel: Event | None = None,
    on_status=None,
) -> list[dict[str, Any]]:
    if Zeroconf is None:
        if on_status:
            on_status("未安裝 zeroconf，略過 mDNS 探索")
        return []
    cancel = cancel or Event()
    if on_status:
        on_status("正在以 mDNS／Bonjour 搜尋 AV 與網路服務…")
    interfaces = [adapter.ipv4] if adapter.ipv4 else None
    zc = None
    try:
        zc = Zeroconf(interfaces=interfaces) if interfaces else Zeroconf()
    except Exception:
        try:
            zc = Zeroconf()
        except Exception:
            return []
    collector = _Collector(zc)
    browsers = []
    try:
        browsers.append(ServiceBrowser(zc, BROWSE_TYPES, collector))
        waited = 0.0
        step = 0.2
        while waited < timeout and not cancel.is_set():
            cancel.wait(step)
            waited += step
        extra_types = [t for t in collector.discovered_types if t not in BROWSE_TYPES]
        if extra_types:
            browsers.append(ServiceBrowser(zc, extra_types, collector))
            extra_wait = min(2.0, timeout)
            waited = 0.0
            while waited < extra_wait and not cancel.is_set():
                cancel.wait(step)
                waited += step
    finally:
        for browser in browsers:
            try:
                browser.cancel()
            except Exception:
                pass
        try:
            zc.close()
        except Exception:
            pass
    return collector.records
