from __future__ import annotations

import ipaddress
import socket
import subprocess
import sys
from typing import Any

import psutil

from app.models import NetworkAdapter


def _is_windows() -> bool:
    return sys.platform == "win32"


def _mac_of(addrs: list[Any]) -> str:
    for addr in addrs:
        family = getattr(addr, "family", None)
        if family in (psutil.AF_LINK, getattr(socket, "AF_PACKET", object())):
            mac = (addr.address or "").replace("-", ":").upper()
            if mac and mac != "00:00:00:00:00:00":
                return mac
    return ""


def _ipv4_of(addrs: list[Any]) -> tuple[str, str]:
    for addr in addrs:
        if addr.family == socket.AF_INET:
            ip = addr.address or ""
            mask = addr.netmask or ""
            if ip and not ip.startswith("127."):
                return ip, mask
    return "", ""


def _adapter_type(name: str, description: str = "") -> str:
    blob = f"{name} {description}".lower()
    if any(k in blob for k in ("wi-fi", "wifi", "wlan", "wireless", "802.11")):
        return "Wi-Fi"
    if any(k in blob for k in ("bluetooth", "bt-")):
        return "Bluetooth"
    if any(k in blob for k in ("vpn", "tun", "tap", "wireguard", "ppp")):
        return "VPN"
    if any(k in blob for k in ("virtual", "hyper-v", "vmware", "vbox", "wsl", "vethernet")):
        return "虛擬"
    if any(k in blob for k in ("ethernet", "eth", "lan", "nic", "gbE".lower())):
        return "乙太網路"
    return "其他"


def _windows_adapter_meta() -> dict[str, dict[str, str]]:
    """用 PowerShell 補齊介面說明與連線速度（僅 Windows）。"""
    if not _is_windows():
        return {}
    cmd = (
        "Get-NetAdapter | ForEach-Object { "
        "$_.Name + '|' + $_.InterfaceDescription + '|' + $_.LinkSpeed + '|' + $_.Status }"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if result.returncode != 0 or not result.stdout.strip():
        return {}
    lines = [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]
    if not lines:
        return {}
    meta: dict[str, dict[str, str]] = {}
    for line in lines:
        if line.lower().startswith("name|"):
            continue
        parts = [p.strip().strip('"') for p in line.split("|")]
        if len(parts) < 2:
            continue
        name = parts[0]
        meta[name] = {
            "description": parts[1] if len(parts) > 1 else "",
            "link_speed": parts[2] if len(parts) > 2 else "",
            "status": parts[3] if len(parts) > 3 else "",
        }
    return meta


def _parse_speed(stats_speed: int, link_speed_text: str) -> int | None:
    if stats_speed and stats_speed > 0:
        return int(stats_speed)
    text = (link_speed_text or "").lower().replace(" ", "")
    if not text:
        return None
    multipliers = {"gbps": 1000, "mbps": 1, "kbps": 0}
    for suffix, mult in multipliers.items():
        if text.endswith(suffix):
            try:
                value = float(text[: -len(suffix)])
            except ValueError:
                return None
            if suffix == "kbps":
                return 0
            return int(value * mult)
    return None


def _windows_wifi_rate() -> int | None:
    if not _is_windows():
        return None
    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    from app.speed import parse_netsh_wifi_rate

    return parse_netsh_wifi_rate(result.stdout or "")


def list_adapters(include_down: bool = True) -> list[NetworkAdapter]:
    """列出本機網路卡（含 IP、子網、MAC、連線狀態）。"""
    stats_map = psutil.net_if_stats()
    addrs_map = psutil.net_if_addrs()
    win_meta = _windows_adapter_meta()
    adapters: list[NetworkAdapter] = []

    for name, addrs in addrs_map.items():
        lower = name.lower()
        if lower == "lo" or lower.startswith("loopback"):
            continue
        ipv4, netmask = _ipv4_of(addrs)
        mac = _mac_of(addrs)
        stats = stats_map.get(name)
        is_up = bool(stats.isup) if stats else False
        if not include_down and not is_up:
            continue
        network = ""
        prefixlen = 0
        if ipv4 and netmask:
            try:
                iface = ipaddress.IPv4Interface(f"{ipv4}/{netmask}")
                network = str(iface.network)
                prefixlen = iface.network.prefixlen
            except ValueError:
                network = ""
                prefixlen = 0
        extra = win_meta.get(name, {})
        description = extra.get("description", "")
        speed = _parse_speed(getattr(stats, "speed", 0) or 0, extra.get("link_speed", ""))
        if not speed:
            from app.speed import linux_iface_speed_mbps

            speed = linux_iface_speed_mbps(name)
        adapters.append(
            NetworkAdapter(
                name=name,
                ipv4=ipv4,
                netmask=netmask,
                network=network,
                prefixlen=prefixlen,
                mac=mac,
                is_up=is_up,
                speed_mbps=speed,
                description=description,
                adapter_type=_adapter_type(name, description),
            )
        )

    adapters.sort(key=lambda a: (not a.is_up, not bool(a.ipv4), a.name.lower()))
    if _is_windows():
        wifi_rate = _windows_wifi_rate()
        if wifi_rate:
            for adapter in adapters:
                if adapter.adapter_type == "Wi-Fi" and not adapter.speed_mbps:
                    adapter.speed_mbps = wifi_rate
    return adapters


def hosts_for_adapter(adapter: NetworkAdapter, max_hosts: int = 254) -> list[str]:
    """回傳該網卡子網中可掃描的主機 IP（不含網路位址與廣播）。"""
    if not adapter.network:
        return []
    try:
        net = ipaddress.IPv4Network(adapter.network, strict=False)
    except ValueError:
        return []
    hosts = []
    for host in net.hosts():
        ip = str(host)
        if ip == adapter.ipv4:
            continue
        hosts.append(ip)
        if len(hosts) >= max_hosts:
            break
    return hosts
