from __future__ import annotations

import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event, Lock
from typing import Any, Callable

from app.avoip import classify_device
from app.models import NetworkAdapter, NetworkDevice, merge_unique
from app.oui import normalize_mac, vendor_from_mac
from app.scanners.arp_scan import arp_discover
from app.scanners.mdns_scan import mdns_discover
from app.scanners.nmos_scan import probe_nmos
from app.scanners.port_probe import probe_av_ports
from app.scanners.sap_scan import sap_discover
from app.scanners.ssdp_scan import ssdp_discover
from app.scanners.wsd_scan import wsd_discover
from app.speed import ping_rtt_ms

StatusFn = Callable[[str], None]
DeviceFn = Callable[[NetworkDevice], None]


def reverse_hostname(ip: str, timeout: float = 0.8) -> str:
    old = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)
    try:
        name, _, _ = socket.gethostbyaddr(ip)
        return name.rstrip(".")
    except (OSError, socket.herror, socket.gaierror, TimeoutError):
        return ""
    finally:
        socket.setdefaulttimeout(old)


class DeviceIndex:
    def __init__(self, nic_name: str) -> None:
        self.nic_name = nic_name
        self._by_ip: dict[str, NetworkDevice] = {}
        self._lock = Lock()

    def upsert(self, **kwargs: Any) -> NetworkDevice:
        ip = str(kwargs.get("ip") or "")
        mac = normalize_mac(str(kwargs.get("mac") or ""))
        with self._lock:
            device = self._by_ip.get(ip) if ip else None
            if device is None and mac:
                for existing in self._by_ip.values():
                    if existing.mac and existing.mac == mac:
                        device = existing
                        break
            if device is None:
                device = NetworkDevice(ip=ip, mac=mac, nic_name=self.nic_name)
                if ip:
                    self._by_ip[ip] = device
            if ip and not device.ip:
                device.ip = ip
                self._by_ip[ip] = device
            if mac and not device.mac:
                device.mac = mac
            if kwargs.get("hostname"):
                device.hostname = device.hostname or str(kwargs["hostname"])
            src = kwargs.get("source")
            if src:
                device.discovery_sources = merge_unique(device.discovery_sources + [str(src)])
            if kwargs.get("mdns"):
                device.mdns.append(kwargs["mdns"])
            if kwargs.get("ssdp"):
                device.ssdp.append(kwargs["ssdp"])
            if kwargs.get("sap"):
                device.sap.append(kwargs["sap"])
            if kwargs.get("nmos"):
                device.nmos = kwargs["nmos"]
            if kwargs.get("port") is not None:
                port = int(kwargs["port"])
                if port not in device.open_ports:
                    device.open_ports.append(port)
                    device.open_ports.sort()
            if kwargs.get("banner"):
                device.banners[str(kwargs.get("port"))] = str(kwargs["banner"])[:300]
            if kwargs.get("service"):
                device.services = merge_unique(device.services + [str(kwargs["service"])])
            if kwargs.get("rtt_ms") is not None and device.rtt_ms is None:
                try:
                    device.rtt_ms = float(kwargs["rtt_ms"])
                except (TypeError, ValueError):
                    pass
            if kwargs.get("link_speed_mbps") is not None and device.link_speed_mbps is None:
                try:
                    device.link_speed_mbps = int(kwargs["link_speed_mbps"])
                except (TypeError, ValueError):
                    pass
            if device.mac and not device.vendor:
                device.vendor = vendor_from_mac(device.mac)
            return device

    def all(self) -> list[NetworkDevice]:
        with self._lock:
            devices = list(self._by_ip.values())
        devices.sort(key=lambda d: (not d.av.detected, d.ip or "zzz"))
        return devices


def _first_ipv4(ip_list: list[str], fallback: str = "") -> str:
    for ip in ip_list:
        if ip and ip.count(".") == 3:
            return ip
    return fallback


def discover(
    adapter: NetworkAdapter,
    timeout: float = 8.0,
    ping_sweep: bool = True,
    enrich: bool = True,
    cancel: Event | None = None,
    on_status: StatusFn | None = None,
    on_device: DeviceFn | None = None,
    host_limit: int = 254,
) -> list[NetworkDevice]:
    """對選定網卡執行探索並回傳裝置清單。"""
    from app.nic import hosts_for_adapter

    cancel = cancel or Event()
    index = DeviceIndex(adapter.name)

    def status(msg: str) -> None:
        if on_status:
            on_status(msg)

    hosts = hosts_for_adapter(adapter, max_hosts=host_limit) if ping_sweep else []
    if adapter.prefixlen and adapter.prefixlen < 24:
        status(f"子網 {adapter.network} 大於 /24，僅掃描前 {host_limit} 個位址並搭配被動探索")

    mdns_timeout = max(2.0, timeout * 0.55)
    ssdp_timeout = max(1.5, timeout * 0.4)
    sap_timeout = max(1.5, timeout * 0.4)
    wsd_timeout = max(1.2, timeout * 0.3)

    with ThreadPoolExecutor(max_workers=5) as pool:
        futs = {
            pool.submit(arp_discover, adapter, hosts, cancel, 48, status): "arp",
            pool.submit(mdns_discover, adapter, mdns_timeout, cancel, status): "mdns",
            pool.submit(ssdp_discover, adapter, ssdp_timeout, cancel, status): "ssdp",
            pool.submit(sap_discover, adapter, sap_timeout, cancel, status): "sap",
            pool.submit(wsd_discover, adapter, wsd_timeout, cancel, status): "wsd",
        }
        collected: dict[str, Any] = {}
        for fut in as_completed(futs):
            kind = futs[fut]
            try:
                collected[kind] = fut.result()
            except Exception as exc:
                collected[kind] = []
                status(f"{kind} 探索發生錯誤：{exc}")

    for rec in collected.get("arp") or []:
        index.upsert(
            ip=rec.get("ip"),
            mac=rec.get("mac"),
            source="ARP",
            rtt_ms=rec.get("rtt_ms"),
            link_speed_mbps=adapter.speed_mbps,
        )

    for rec in collected.get("mdns") or []:
        ip = _first_ipv4(rec.get("ip_list") or [])
        if not ip:
            continue
        host = str(rec.get("server") or rec.get("name") or "").rstrip(".")
        index.upsert(
            ip=ip,
            hostname=host.split(".")[0] if host else "",
            source="mDNS",
            mdns=rec,
            port=rec.get("port") or None,
            service=str(rec.get("type") or ""),
            link_speed_mbps=adapter.speed_mbps,
        )

    for rec in collected.get("ssdp") or []:
        index.upsert(ip=rec.get("ip"), source="SSDP", ssdp=rec, link_speed_mbps=adapter.speed_mbps)

    for rec in collected.get("sap") or []:
        index.upsert(ip=rec.get("ip"), source="SAP", sap=rec, link_speed_mbps=adapter.speed_mbps)

    for rec in collected.get("wsd") or []:
        for kind in rec.get("kinds") or ["WS-Discovery"]:
            index.upsert(
                ip=rec.get("ip"),
                source="WS-Discovery",
                service=kind,
                link_speed_mbps=adapter.speed_mbps,
            )

    devices = index.all()
    for device in devices:
        if adapter.speed_mbps and not device.link_speed_mbps:
            device.link_speed_mbps = adapter.speed_mbps
    if not enrich or cancel.is_set():
        for device in devices:
            classify_device(device)
            if on_device:
                on_device(device)
        return devices

    status(f"正在解析主機名稱並探測 AV 相關埠（{len(devices)} 台）…")

    def enrich_one(device: NetworkDevice) -> NetworkDevice:
        if cancel.is_set() or not device.ip:
            return classify_device(device)
        if adapter.speed_mbps and not device.link_speed_mbps:
            device.link_speed_mbps = adapter.speed_mbps
        if device.rtt_ms is None:
            device.rtt_ms = ping_rtt_ms(device.ip)
        if not device.hostname:
            device.hostname = reverse_hostname(device.ip)
        ports, tcp_rtt = probe_av_ports(device.ip, cancel=cancel)
        if device.rtt_ms is None and tcp_rtt is not None:
            device.rtt_ms = tcp_rtt
        for port, banner in ports.items():
            if port not in device.open_ports:
                device.open_ports.append(port)
            if banner:
                device.banners[str(port)] = banner[:300]
        device.open_ports.sort()
        nmos_ports = tuple(p for p in (3211, 80, 8080, 3210) if p in ports)
        if nmos_ports or 3211 in device.open_ports:
            nmos = probe_nmos(device.ip, ports=nmos_ports or (3211, 80))
            if nmos:
                device.nmos = nmos
                device.discovery_sources = merge_unique(device.discovery_sources + ["NMOS"])
        if device.mac and not device.vendor:
            device.vendor = vendor_from_mac(device.mac)
        return classify_device(device)

    enriched: list[NetworkDevice] = []
    with ThreadPoolExecutor(max_workers=24) as pool:
        futs = [pool.submit(enrich_one, d) for d in devices]
        for fut in as_completed(futs):
            if cancel.is_set():
                break
            try:
                device = fut.result()
            except Exception:
                continue
            enriched.append(device)
            if on_device:
                on_device(device)

    if not enriched:
        enriched = [classify_device(d) for d in devices]
    enriched.sort(key=lambda d: (not d.av.detected, d.ip or "zzz"))
    status(f"探索完成，共 {len(enriched)} 台裝置")
    return enriched
