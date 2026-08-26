from __future__ import annotations

import ipaddress
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event

from app.models import NetworkAdapter
from app.speed import ping_rtt_ms

_WIN_ARP_LINE = re.compile(
    r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9A-Fa-f]{2}(?:[-:][0-9A-Fa-f]{2}){5})\s+\S+",
    re.MULTILINE,
)
_LINUX_ARP_LINE = re.compile(
    r"^(\d{1,3}(?:\.\d{1,3}){3})\s+\S+\s+\S+\s+([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\s+",
    re.MULTILINE,
)


def parse_windows_arp(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for line in text.splitlines():
        match = _WIN_ARP_LINE.match(line)
        if not match:
            continue
        ip, mac = match.group(1), match.group(2).replace("-", ":").upper()
        if mac in {"FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"}:
            continue
        found.append((ip, mac))
    return found


def parse_linux_arp(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for match in _LINUX_ARP_LINE.finditer(text):
        ip, mac = match.group(1), match.group(2).upper()
        if mac in {"FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"}:
            continue
        found.append((ip, mac))
    return found


def _read_arp_table() -> list[tuple[str, str]]:
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                ["arp", "-a"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        return parse_windows_arp(result.stdout or "")
    try:
        with open("/proc/net/arp", encoding="utf-8") as handle:
            return parse_linux_arp(handle.read())
    except OSError:
        try:
            result = subprocess.run(
                ["ip", "-4", "neigh"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        found: list[tuple[str, str]] = []
        for line in (result.stdout or "").splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[0].count(".") == 3:
                ip = parts[0]
                try:
                    mac_idx = parts.index("lladdr") + 1
                    mac = parts[mac_idx].upper()
                except (ValueError, IndexError):
                    continue
                found.append((ip, mac))
        return found


def _ping_one(ip: str, timeout_ms: int = 250) -> tuple[str, float | None]:
    return ip, ping_rtt_ms(ip, timeout_ms=timeout_ms)


def arp_discover(
    adapter: NetworkAdapter,
    hosts: list[str],
    cancel: Event | None = None,
    workers: int = 48,
    on_status=None,
) -> list[dict]:
    """對選定網卡子網做 ICMP 喚醒後讀取 ARP 表。"""
    cancel = cancel or Event()
    rtt_by_ip: dict[str, float] = {}
    if hosts:
        if on_status:
            on_status(f"正在對 {adapter.name} 子網進行 ARP／Ping 探索（{len(hosts)} 個位址）…")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_ping_one, ip) for ip in hosts]
            for fut in as_completed(futures):
                if cancel.is_set():
                    break
                try:
                    ip, rtt = fut.result()
                except Exception:
                    continue
                if rtt is not None:
                    rtt_by_ip[ip] = rtt

    network = None
    if adapter.network:
        try:
            network = ipaddress.IPv4Network(adapter.network, strict=False)
        except ValueError:
            network = None

    results: list[dict] = []
    seen: set[str] = set()
    for ip, mac in _read_arp_table():
        if ip == adapter.ipv4:
            continue
        if network:
            try:
                if ipaddress.IPv4Address(ip) not in network:
                    continue
            except ValueError:
                continue
        key = f"{ip}|{mac}"
        if key in seen:
            continue
        seen.add(key)
        rec: dict = {"ip": ip, "mac": mac, "source": "ARP"}
        if ip in rtt_by_ip:
            rec["rtt_ms"] = rtt_by_ip[ip]
        results.append(rec)
    return results
