from app.gui import format_av, format_general
from app.models import AvOverIpInfo, AvStream, NetworkDevice


def test_format_general_contains_core_fields():
    device = NetworkDevice(
        ip="10.1.1.8",
        mac="00:1D:C1:01:02:03",
        hostname="Dante-Stage",
        vendor="Audinate (Dante)",
        nic_name="Ethernet",
        discovery_sources=["ARP", "mDNS"],
        open_ports=[80, 554],
        services=["RTSP"],
        banners={"554": "RTSP/1.0 200 OK"},
        link_speed_mbps=1000,
        rtt_ms=2,
    )
    text = format_general(device)
    assert "10.1.1.8" in text
    assert "Dante-Stage" in text
    assert "554" in text
    assert "http://10.1.1.8/" in text
    assert "1.0 Gbps" in text


def test_format_av_with_stream():
    device = NetworkDevice(
        ip="10.1.1.8",
        av=AvOverIpInfo(
            detected=True,
            protocols=["AES67 / SAP"],
            role="AES67 Sender",
            ptp_domain="0",
            streams=[
                AvStream(
                    name="Mix L-R",
                    media="audio",
                    codec="L24",
                    sample_rate="48000",
                    channels="2",
                    multicast="239.69.1.1/32",
                    port="5004",
                )
            ],
            notes=["SAP 工作階段：Mix L-R"],
        ),
    )
    text = format_av(device)
    assert "AES67" in text
    assert "48000" in text
    assert "Mix L-R" in text


def test_format_av_negative():
    text = format_av(NetworkDevice(ip="10.1.1.9"))
    assert "未偵測到" in text
