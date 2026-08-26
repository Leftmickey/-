from app.models import NetworkDevice
from app.webpages import normalize_http_url, preferred_web_url, web_urls_for_device


def test_reject_unsafe_urls():
    assert normalize_http_url("javascript:alert(1)") == ""
    assert normalize_http_url("file:///etc/passwd") == ""
    assert normalize_http_url("http://192.168.1.8/admin") == "http://192.168.1.8/admin"


def test_urls_from_ssdp_and_ports():
    device = NetworkDevice(
        ip="192.168.10.80",
        open_ports=[80, 554],
        ssdp=[{"location": "http://192.168.10.80/onvif/device_service"}],
    )
    urls = web_urls_for_device(device)
    assert urls[0] == "http://192.168.10.80/onvif/device_service"
    assert "http://192.168.10.80/" in urls


def test_fallback_http_when_no_ports():
    device = NetworkDevice(ip="10.0.0.9")
    assert preferred_web_url(device) == "http://10.0.0.9/"


def test_https_and_nmos():
    device = NetworkDevice(
        ip="10.0.0.40",
        open_ports=[443, 3211],
        nmos={"href": "http://10.0.0.40:3211/x-nmos/node/v1.2/self"},
    )
    urls = web_urls_for_device(device)
    assert "http://10.0.0.40:3211/x-nmos/node/v1.2/self" in urls
    assert "https://10.0.0.40/" in urls
