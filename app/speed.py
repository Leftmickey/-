from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from app.models import NetworkDevice

_PING_EQ = re.compile(r"(?:time|時間)\s*=\s*([\d.]+)\s*ms", re.I)
_PING_LT = re.compile(r"(?:time|時間)\s*<\s*1\s*ms", re.I)


def format_link_speed(mbps: int | float | None) -> str:
    """把 Mbps 數值格式化成 Windows 常見的連線速度字串。"""
    if mbps is None:
        return ""
    try:
        value = float(mbps)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    if value >= 1000:
        gbps = value / 1000.0
        if abs(gbps - round(gbps)) < 0.05:
            return f"{int(round(gbps))}.0 Gbps"
        return f"{gbps:.1f} Gbps"
    if value >= 1:
        if abs(value - round(value)) < 0.05:
            return f"{int(round(value))} Mbps"
        return f"{value:.1f} Mbps"
    return f"{int(value * 1000)} Kbps"


def format_rtt(ms: float | None) -> str:
    if ms is None:
        return ""
    try:
        value = float(ms)
    except (TypeError, ValueError):
        return ""
    if value < 1:
        return "<1 ms"
    if value < 10:
        return f"{value:.1f} ms"
    return f"{value:.0f} ms"


def device_speed_text(device: NetworkDevice) -> str:
    speed = format_link_speed(device.link_speed_mbps)
    rtt = format_rtt(device.rtt_ms)
    if speed and rtt:
        return f"{speed}（{rtt}）"
    return speed or (f"延遲 {rtt}" if rtt else "—")


def parse_ping_rtt_ms(text: str) -> float | None:
    if not text:
        return None
    if _PING_LT.search(text):
        return 0.5
    match = _PING_EQ.search(text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def ping_rtt_ms(ip: str, timeout_ms: int = 400) -> float | None:
    """對單一主機送一個 ICMP echo，回傳 RTT（毫秒）。"""
    if not ip:
        return None
    if sys.platform == "win32":
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), ip]
    else:
        sec = max(1, int((timeout_ms + 999) // 1000))
        cmd = ["ping", "-c", "1", "-W", str(sec), ip]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    blob = (result.stdout or "") + "\n" + (result.stderr or "")
    return parse_ping_rtt_ms(blob)


def linux_iface_speed_mbps(name: str) -> int | None:
    if sys.platform == "win32" or not name:
        return None
    path = Path("/sys/class/net") / name / "speed"
    try:
        raw = path.read_text(encoding="utf-8").strip()
        value = int(raw)
    except (OSError, ValueError):
        return None
    return value if value > 0 else None


def parse_netsh_wifi_rate(text: str) -> int | None:
    """從 `netsh wlan show interfaces` 取出接收速率（Mbps）。"""
    rx = None
    for line in (text or "").splitlines():
        lower = line.lower()
        if "receive rate" in lower or "接收速率" in line or "接收速度" in line:
            nums = re.findall(r"([\d.]+)", line)
            if nums:
                try:
                    rx = int(float(nums[-1]))
                except ValueError:
                    continue
    return rx if rx and rx > 0 else None
