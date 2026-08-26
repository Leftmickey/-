from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class NetworkAdapter:
    """本機網路介面卡。"""

    name: str
    ipv4: str
    netmask: str
    network: str
    prefixlen: int
    mac: str
    is_up: bool
    speed_mbps: int | None = None
    description: str = ""
    adapter_type: str = ""

    def label(self) -> str:
        status = "已連線" if self.is_up else "未連線"
        ip = self.ipv4 or "無 IPv4"
        return f"{self.name}  |  {ip}  |  {status}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AvStream:
    """單一 AV over IP 串流／工作階段。"""

    name: str = ""
    direction: str = ""  # sender / receiver / session
    media: str = ""  # audio / video / data
    codec: str = ""
    sample_rate: str = ""
    channels: str = ""
    bit_depth: str = ""
    video_format: str = ""
    multicast: str = ""
    port: str = ""
    ptp_clock: str = ""
    ptp_domain: str = ""
    packet_time: str = ""
    extra: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AvOverIpInfo:
    """裝置的 AV over IP 彙總屬性。"""

    detected: bool = False
    protocols: list[str] = field(default_factory=list)
    role: str = ""
    streams: list[AvStream] = field(default_factory=list)
    ptp_domain: str = ""
    ptp_clock: str = ""
    nmos_id: str = ""
    nmos_label: str = ""
    nmos_href: str = ""
    notes: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


@dataclass
class NetworkDevice:
    """網卡所在區網中發現的裝置。"""

    ip: str = ""
    mac: str = ""
    hostname: str = ""
    vendor: str = ""
    nic_name: str = ""
    discovery_sources: list[str] = field(default_factory=list)
    open_ports: list[int] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    banners: dict[str, str] = field(default_factory=dict)
    mdns: list[dict[str, Any]] = field(default_factory=list)
    ssdp: list[dict[str, Any]] = field(default_factory=list)
    sap: list[dict[str, Any]] = field(default_factory=list)
    nmos: dict[str, Any] = field(default_factory=dict)
    av: AvOverIpInfo = field(default_factory=AvOverIpInfo)
    link_speed_mbps: int | None = None
    rtt_ms: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def display_name(self) -> str:
        return self.hostname or self.ip or self.mac or "(未知)"

    def av_summary(self) -> str:
        if not self.av.detected:
            return "—"
        return " / ".join(self.av.protocols) or "AV over IP"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


def merge_unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out
