from __future__ import annotations

import re
from typing import Any

from app.models import AvOverIpInfo, AvStream, NetworkDevice, merge_unique

# mDNS 服務型別 → AV 協定名稱
MDNS_PROTOCOL_MAP: dict[str, str] = {
    "_ndi._tcp": "NDI",
    "_ndi._udp": "NDI",
    "_ndihx._tcp": "NDI|HX",
    "_netaudio-arc._udp": "Dante ARC",
    "_netaudio-cmc._udp": "Dante CMC",
    "_netaudio-dbc._udp": "Dante DBC",
    "_netaudio-chan._udp": "Dante Channel",
    "_dante._tcp": "Dante",
    "_ravenna._tcp": "Ravenna",
    "_ravenna._udp": "Ravenna",
    "_ravenna_session._tcp": "Ravenna Session",
    "_aes67._tcp": "AES67",
    "_rtsp._tcp": "RTSP",
    "_onvif._tcp": "ONVIF",
    "_nmos-node._tcp": "NMOS Node (ST 2110)",
    "_nmos-registration._tcp": "NMOS Registry",
    "_nmos-query._tcp": "NMOS Query",
    "_qsys._tcp": "Q-SYS",
    "_qsys._udp": "Q-SYS",
    "_shure-discov._udp": "Shure",
    "_shure._tcp": "Shure",
    "_airplay._tcp": "AirPlay",
    "_raop._tcp": "AirPlay RAOP",
    "_googlecast._tcp": "Chromecast",
    "_spotify-connect._tcp": "Spotify Connect",
    "_companion-link._tcp": "Apple Companion",
    "_blackmagic._tcp": "Blackmagic",
    "_blackmagic._udp": "Blackmagic",
    "_aja._tcp": "AJA",
    "_mbus._tcp": "Magewell",
    "_http._tcp": "HTTP",
    "_https._tcp": "HTTPS",
    "_smb._tcp": "SMB",
    "_workstation._tcp": "Workstation",
    "_ssh._tcp": "SSH",
    "_scream._udp": "Scream Audio",
    "_hap._tcp": "HomeKit",
    "_ipp._tcp": "IPP",
    "_printer._tcp": "Printer",
    "_scanner._tcp": "Scanner",
    "_uscan._tcp": "AirScan",
}

PORT_HINTS: dict[int, str] = {
    80: "HTTP",
    443: "HTTPS",
    554: "RTSP",
    1720: "H.323",
    1935: "RTMP",
    319: "PTP Event",
    320: "PTP General",
    3210: "NMOS",
    3211: "NMOS",
    3702: "WS-Discovery",
    5004: "RTP",
    5005: "RTCP",
    5060: "SIP",
    5353: "mDNS",
    5960: "NDI",
    5961: "NDI",
    5962: "NDI",
    8000: "HTTP-alt",
    8080: "HTTP-alt",
    8554: "RTSP",
    8888: "HTTP-alt",
    9000: "SRT",
    9875: "SAP (AES67)",
    9100: "PJL",
    52381: "VISCA over IP",
}

AV_PORTS = {554, 8554, 1935, 3210, 3211, 5960, 5961, 5962, 5004, 9875, 52381, 1720, 5060, 9000}

_AV_KEYWORDS = (
    "dante",
    "aes67",
    "ravenna",
    "ndi",
    "nmos",
    "st2110",
    "st 2110",
    "smpte",
    "onvif",
    "rtsp",
    "rtp",
    "sdi",
    "sdi over ip",
    "jpegxs",
    "jpeg-xs",
    "sdvoe",
    "visionary",
    "magewell",
    "birddog",
    "kiloview",
    "aja",
    "blackmagic",
    "q-sys",
    "qsys",
    "shure",
    "yamaha",
    "biamp",
    "tesira",
    "airplay",
    "chromecast",
    "visca",
    "h.264",
    "h.265",
    "hevc",
    "srt",
    "rtmp",
    "sap",
    "ptp",
    "ieee1588",
    "milan",
    "avb",
    "aes70",
)


def _service_type_key(service_type: str) -> str:
    text = (service_type or "").lower().rstrip(".")
    if text.endswith(".local"):
        text = text[: -len(".local")].rstrip(".")
    return text


def protocol_from_mdns_type(service_type: str) -> str | None:
    key = _service_type_key(service_type)
    if key in MDNS_PROTOCOL_MAP:
        return MDNS_PROTOCOL_MAP[key]
    # 有些實作會帶完整名稱，例如 MyDev._ndi._tcp.local.
    for pattern, name in MDNS_PROTOCOL_MAP.items():
        if pattern in key:
            return name
    return None


def parse_sdp(text: str) -> dict[str, Any]:
    """解析 SAP / AES67 / NMOS 常見的 SDP 內容。"""
    session: dict[str, Any] = {
        "name": "",
        "origin": "",
        "connection": "",
        "media": [],
        "attributes": [],
        "ptp_clock": "",
        "ptp_domain": "",
    }
    current_media: dict[str, Any] | None = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if key == "s":
            session["name"] = value
        elif key == "o":
            session["origin"] = value
        elif key == "c":
            target = current_media if current_media is not None else session
            target["connection"] = value
        elif key == "m":
            current_media = {"media_line": value, "attributes": [], "connection": ""}
            session["media"].append(current_media)
        elif key == "a":
            bucket = current_media["attributes"] if current_media is not None else session["attributes"]
            bucket.append(value)
            if value.startswith("ts-refclk:"):
                session["ptp_clock"] = value.split(":", 1)[-1]
                domain_match = re.search(r":(\d+)\s*$", value)
                if domain_match:
                    session["ptp_domain"] = domain_match.group(1)
            if value.startswith("rtpmap:"):
                if current_media is not None:
                    current_media["rtpmap"] = value.split(":", 1)[-1]
            if value.startswith("ptime:"):
                if current_media is not None:
                    current_media["ptime"] = value.split(":", 1)[-1]
    return session


def streams_from_sdp(sdp: dict[str, Any]) -> list[AvStream]:
    streams: list[AvStream] = []
    medias = sdp.get("media") or []
    if not medias:
        if sdp.get("name") or sdp.get("connection"):
            streams.append(
                AvStream(
                    name=sdp.get("name", ""),
                    media="unknown",
                    multicast=_multicast_from_connection(sdp.get("connection", "")),
                    ptp_clock=sdp.get("ptp_clock", ""),
                    ptp_domain=sdp.get("ptp_domain", ""),
                )
            )
        return streams

    for media in medias:
        media_line = media.get("media_line", "")
        parts = media_line.split()
        kind = parts[0] if parts else ""
        port = parts[1] if len(parts) > 1 else ""
        codec = ""
        sample_rate = ""
        channels = ""
        bit_depth = ""
        rtpmap = media.get("rtpmap", "")
        # 例: 96 L24/48000/2
        if rtpmap:
            payload = rtpmap.split(None, 1)
            fmt = payload[1] if len(payload) > 1 else payload[0]
            segs = fmt.split("/")
            codec = segs[0]
            if codec.upper().startswith("L") and codec[1:].isdigit():
                bit_depth = codec[1:]
            if len(segs) > 1:
                sample_rate = segs[1]
            if len(segs) > 2:
                channels = segs[2]
        conn = media.get("connection") or sdp.get("connection", "")
        streams.append(
            AvStream(
                name=sdp.get("name", ""),
                direction="session",
                media=kind,
                codec=codec,
                sample_rate=sample_rate,
                channels=channels,
                bit_depth=bit_depth,
                multicast=_multicast_from_connection(conn),
                port=port,
                ptp_clock=sdp.get("ptp_clock", ""),
                ptp_domain=sdp.get("ptp_domain", ""),
                packet_time=media.get("ptime", ""),
            )
        )
    return streams


def _multicast_from_connection(conn: str) -> str:
    # IN IP4 239.69.1.1/32
    if not conn:
        return ""
    parts = conn.split()
    if len(parts) >= 3:
        return parts[2]
    return conn


def _looks_like_av_text(*parts: str) -> bool:
    blob = " ".join(p for p in parts if p).lower()
    return any(k in blob for k in _AV_KEYWORDS)


def classify_device(device: NetworkDevice) -> NetworkDevice:
    """依探索結果填入 AV over IP 屬性。"""
    protocols: list[str] = []
    notes: list[str] = []
    streams: list[AvStream] = []
    role = ""
    extra: dict[str, Any] = {}

    for svc in device.mdns:
        stype = str(svc.get("type") or svc.get("service_type") or "")
        proto = protocol_from_mdns_type(stype)
        if proto and proto not in {"HTTP", "HTTPS", "SMB", "Workstation", "SSH", "IPP", "Printer", "Scanner", "AirScan"}:
            protocols.append(proto)
            name = str(svc.get("name") or "")
            streams.append(
                AvStream(
                    name=name,
                    direction="advertised",
                    media=_media_guess(proto),
                    extra={"mdns_type": stype, "port": str(svc.get("port") or "")},
                )
            )
            if proto.startswith("Dante"):
                role = role or "Dante Node"
            elif proto.startswith("NDI"):
                role = role or "NDI Source"
            elif "NMOS" in proto:
                role = role or "NMOS Node"
            elif proto in {"RTSP", "ONVIF"}:
                role = role or "Video Source"
        elif proto:
            device.services = merge_unique(device.services + [proto])

    for sap in device.sap:
        sdp_text = str(sap.get("sdp") or "")
        parsed = sap.get("parsed") or parse_sdp(sdp_text)
        protocols.append("AES67 / SAP")
        streams.extend(streams_from_sdp(parsed))
        notes.append(f"SAP 工作階段：{parsed.get('name') or '(未命名)'}")
        extra["sap"] = parsed
        role = role or "AES67 Sender"

    if device.nmos:
        protocols.append("NMOS IS-04")
        label = str(device.nmos.get("label") or device.nmos.get("id") or "")
        notes.append(f"NMOS：{label}") if label else None
        role = role or "NMOS Node"
        extra["nmos"] = {k: device.nmos[k] for k in ("id", "label", "href", "version") if k in device.nmos}
        for sender in device.nmos.get("senders") or []:
            streams.append(
                AvStream(
                    name=str(sender.get("label") or sender.get("id") or "sender"),
                    direction="sender",
                    extra={"manifest": str(sender.get("manifest_href") or "")},
                )
            )
        for receiver in device.nmos.get("receivers") or []:
            streams.append(
                AvStream(
                    name=str(receiver.get("label") or receiver.get("id") or "receiver"),
                    direction="receiver",
                )
            )

    for rec in device.ssdp:
        st = str(rec.get("st") or rec.get("nt") or "")
        server = str(rec.get("server") or "")
        if "onvif" in st.lower() or "onvif" in server.lower():
            protocols.append("ONVIF")
            role = role or "ONVIF Camera"
        if any(k in (st + server).lower() for k in ("mediarenderer", "mediaserver", "avtransport", "dlna")):
            protocols.append("UPnP / DLNA")
            role = role or "Media Device"

    av_port_hits = [p for p in device.open_ports if p in AV_PORTS]
    for port in av_port_hits:
        hint = PORT_HINTS.get(port)
        if hint:
            protocols.append(hint)
            device.services = merge_unique(device.services + [hint])

    vendor = (device.vendor or "").lower()
    if "audinate" in vendor or "dante" in vendor:
        protocols.append("Dante")
        role = role or "Dante Device"
        notes.append("MAC OUI 顯示為 Audinate（Dante）")
    if "blackmagic" in vendor:
        protocols.append("Blackmagic")
        role = role or "Blackmagic Device"
    if "yamaha" in vendor:
        notes.append("Yamaha 裝置，可能支援 Dante / AES67")

    if _looks_like_av_text(device.hostname, " ".join(device.services), str(device.banners)):
        if not protocols:
            protocols.append("疑似 AV over IP")
            notes.append("主機名稱或服務字串含影音關鍵字")

    protocols = merge_unique(protocols)
    # 去掉純網路服務以免被當成 AV
    generic = {"HTTP", "HTTPS", "SMB", "Workstation", "SSH", "IPP", "Printer", "Scanner", "AirScan", "PJL"}
    av_protocols = [p for p in protocols if p not in generic]

    ptp_domain = ""
    ptp_clock = ""
    for stream in streams:
        ptp_domain = ptp_domain or stream.ptp_domain
        ptp_clock = ptp_clock or stream.ptp_clock

    device.av = AvOverIpInfo(
        detected=bool(av_protocols),
        protocols=av_protocols,
        role=role,
        streams=streams,
        ptp_domain=ptp_domain,
        ptp_clock=ptp_clock,
        nmos_id=str(device.nmos.get("id") or ""),
        nmos_label=str(device.nmos.get("label") or ""),
        nmos_href=str(device.nmos.get("href") or ""),
        notes=merge_unique([n for n in notes if n]),
        extra=extra,
    )
    device.services = merge_unique(device.services + av_protocols)
    return device


def _media_guess(protocol: str) -> str:
    p = protocol.lower()
    if any(k in p for k in ("dante", "aes67", "ravenna", "raop", "airplay", "shure", "q-sys", "scream")):
        return "audio"
    if any(k in p for k in ("ndi", "rtsp", "onvif", "nmos", "2110", "blackmagic", "visca", "chromecast")):
        return "video"
    return "av"


def tcp_ports_to_probe() -> list[int]:
    """僅探測常見 AV / 管理埠，不是通用掃埠。"""
    return [80, 443, 554, 8554, 1935, 3211, 5960, 8000, 8080, 52381]
