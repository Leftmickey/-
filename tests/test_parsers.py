from app.scanners.arp_scan import parse_linux_arp, parse_windows_arp
from app.scanners.nmos_scan import parse_nmos_self
from app.scanners.sap_scan import parse_sap_packet
from app.scanners.ssdp_scan import parse_ssdp_response
from app.scanners.wsd_scan import parse_wsd_response


WINDOWS_ARP = """
Interface: 192.168.10.5 --- 0x12
  Internet Address      Physical Address      Type
  192.168.10.1          00-11-22-33-44-55     dynamic
  192.168.10.30         00-1d-c1-aa-bb-cc     dynamic
  192.168.10.255        ff-ff-ff-ff-ff-ff     static
"""

LINUX_ARP = """IP address       HW type     Flags       HW address            Mask     Device
192.168.10.1     0x1         0x2         00:11:22:33:44:55     *        eth0
192.168.10.30    0x1         0x2         00:1d:c1:aa:bb:cc     *        eth0
0.0.0.0          0x1         0x0         00:00:00:00:00:00     *        eth0
"""


def test_parse_windows_arp():
    rows = parse_windows_arp(WINDOWS_ARP)
    ips = {ip for ip, _mac in rows}
    assert "192.168.10.1" in ips
    assert "192.168.10.30" in ips
    assert "192.168.10.255" not in ips
    macs = dict(rows)
    assert macs["192.168.10.30"] == "00:1D:C1:AA:BB:CC"


def test_parse_linux_arp():
    rows = parse_linux_arp(LINUX_ARP)
    assert ("192.168.10.1", "00:11:22:33:44:55") in rows
    assert all(mac != "00:00:00:00:00:00" for _ip, mac in rows)


def test_parse_ssdp_onvif():
    payload = (
        b"HTTP/1.1 200 OK\r\n"
        b"CACHE-CONTROL: max-age=1800\r\n"
        b"ST: urn:schemas-upnp-org:device:NetworkVideoTransmitter:1\r\n"
        b"SERVER: gSOAP/2.8 ONVIF camera\r\n"
        b"LOCATION: http://192.168.10.80/onvif/device_service\r\n"
        b"USN: uuid:camera-1\r\n"
        b"\r\n"
    )
    rec = parse_ssdp_response(payload, "192.168.10.80")
    assert rec is not None
    assert rec["ip"] == "192.168.10.80"
    assert "onvif" in rec["server"].lower()
    assert rec["location"].endswith("device_service")


def test_parse_sap_raw_sdp():
    sdp = b"v=0\r\no=- 1 1 IN IP4 10.0.0.8\r\ns=AES67\r\nc=IN IP4 239.1.2.3/32\r\nm=audio 5004 RTP/AVP 96\r\n"
    rec = parse_sap_packet(sdp, "10.0.0.8")
    assert rec is not None
    assert rec["parsed"]["name"] == "AES67"
    assert rec["ip"] == "10.0.0.8"


def test_parse_wsd_onvif():
    xml = b"<Envelope><Body><ProbeMatches><Types>dn:NetworkVideoTransmitter</Types></ProbeMatches></Body></Envelope>"
    rec = parse_wsd_response(xml, "10.0.0.9")
    assert rec is not None
    assert "ONVIF" in rec["kinds"]


def test_parse_nmos_self():
    parsed = parse_nmos_self({"id": "abc", "label": "Gate", "hostname": "gw"}, href="http://x")
    assert parsed["id"] == "abc"
    assert parsed["label"] == "Gate"
    assert parsed["href"] == "http://x"
