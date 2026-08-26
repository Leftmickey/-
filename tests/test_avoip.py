from __future__ import annotations

from app.avoip import classify_device, parse_sdp, protocol_from_mdns_type, streams_from_sdp
from app.models import NetworkDevice


AES67_SDP = """v=0
o=- 1 1 IN IP4 192.168.10.21
s=Stage Mix L-R
c=IN IP4 239.69.12.4/32
t=0 0
m=audio 5004 RTP/AVP 96
a=rtpmap:96 L24/48000/2
a=ptime:1
a=ts-refclk:ptp=IEEE1588-2008:00-1D-C1-FF-FE-12-34-56:0
a=mediaclk:direct=0
"""


def test_mdns_protocol_map():
    assert protocol_from_mdns_type("_ndi._tcp.local.") == "NDI"
    assert protocol_from_mdns_type("Cam._netaudio-arc._udp.local.") == "Dante ARC"
    assert protocol_from_mdns_type("_nmos-node._tcp.local.") == "NMOS Node (ST 2110)"


def test_parse_aes67_sdp():
    parsed = parse_sdp(AES67_SDP)
    assert parsed["name"] == "Stage Mix L-R"
    assert parsed["ptp_domain"] == "0"
    assert "IEEE1588-2008" in parsed["ptp_clock"]
    streams = streams_from_sdp(parsed)
    assert len(streams) == 1
    assert streams[0].codec == "L24"
    assert streams[0].bit_depth == "24"
    assert streams[0].sample_rate == "48000"
    assert streams[0].channels == "2"
    assert streams[0].multicast.startswith("239.69.12.4")
    assert streams[0].port == "5004"


def test_classify_dante_mdns():
    device = NetworkDevice(
        ip="192.168.10.30",
        mac="00:1D:C1:00:11:22",
        hostname="Console-Stage",
        mdns=[{"name": "Console._netaudio-cmc._udp.local.", "type": "_netaudio-cmc._udp.local.", "port": 4440}],
    )
    classify_device(device)
    assert device.av.detected
    assert any("Dante" in p for p in device.av.protocols)
    assert device.av.role == "Dante Node"


def test_classify_nmos():
    device = NetworkDevice(
        ip="192.168.10.40",
        nmos={
            "id": "node-1",
            "label": "ST2110 Gateway",
            "href": "http://192.168.10.40:3211/",
            "senders": [{"label": "Cam1", "id": "s1"}],
            "receivers": [{"label": "Mon1", "id": "r1"}],
        },
    )
    classify_device(device)
    assert "NMOS IS-04" in device.av.protocols
    assert len(device.av.streams) == 2
    assert device.av.nmos_label == "ST2110 Gateway"


def test_classify_generic_pc_not_av():
    device = NetworkDevice(
        ip="192.168.10.50",
        hostname="DESKTOP-ABC",
        open_ports=[80],
        mdns=[{"name": "PC._http._tcp.local.", "type": "_http._tcp.local.", "port": 80}],
    )
    classify_device(device)
    assert device.av.detected is False
