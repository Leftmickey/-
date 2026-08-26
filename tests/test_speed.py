from app.speed import device_speed_text, format_link_speed, parse_netsh_wifi_rate, parse_ping_rtt_ms
from app.models import NetworkDevice


def test_format_link_speed():
    assert format_link_speed(1000) == "1.0 Gbps"
    assert format_link_speed(2500) == "2.5 Gbps"
    assert format_link_speed(100) == "100 Mbps"
    assert format_link_speed(0) == ""
    assert format_link_speed(None) == ""


def test_parse_ping_rtt_windows_and_linux():
    win = "Reply from 192.168.1.1: bytes=32 time=2ms TTL=64"
    assert parse_ping_rtt_ms(win) == 2
    win_zh = "來自 192.168.1.1 的回覆: 位元組=32 時間=1ms TTL=64"
    assert parse_ping_rtt_ms(win_zh) == 1
    win_lt = "Reply from 192.168.1.1: bytes=32 time<1ms TTL=64"
    assert parse_ping_rtt_ms(win_lt) == 0.5
    linux = "64 bytes from 192.168.1.1: icmp_seq=1 ttl=64 time=0.432 ms"
    assert parse_ping_rtt_ms(linux) == 0.432
    assert parse_ping_rtt_ms("request timed out") is None


def test_device_speed_text_combines_nic_and_rtt():
    device = NetworkDevice(ip="10.0.0.1", link_speed_mbps=1000, rtt_ms=1.2)
    text = device_speed_text(device)
    assert "1.0 Gbps" in text
    assert "1.2 ms" in text
    assert device_speed_text(NetworkDevice(ip="10.0.0.2")) == "—"


def test_tcp_connect_rtt_localhost():
    import socket
    import threading
    from app.scanners.port_probe import probe_av_ports

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    stop = False

    def accept() -> None:
        while not stop:
            server.settimeout(0.3)
            try:
                conn, _addr = server.accept()
            except OSError:
                continue
            conn.close()

    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    try:
        found, rtt = probe_av_ports("127.0.0.1", ports=[port])
        assert port in found
        assert rtt is not None
        assert rtt < 200
    finally:
        stop = True
        server.close()


def test_parse_netsh_wifi_rate():
    sample = """
    Name                   : Wi-Fi
    Receive rate (Mbps)    : 866
    Transmit rate (Mbps)   : 866
    """
    assert parse_netsh_wifi_rate(sample) == 866
