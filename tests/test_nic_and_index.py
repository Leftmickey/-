from app.discovery import DeviceIndex
from app.models import NetworkAdapter
from app.nic import hosts_for_adapter, list_adapters


def test_list_adapters_returns_list():
    adapters = list_adapters(include_down=True)
    assert isinstance(adapters, list)
    for adapter in adapters:
        assert adapter.name
        assert isinstance(adapter.is_up, bool)


def test_hosts_for_adapter_skips_self_and_limits():
    adapter = NetworkAdapter(
        name="eth0",
        ipv4="192.168.10.5",
        netmask="255.255.255.0",
        network="192.168.10.0/24",
        prefixlen=24,
        mac="AA:BB:CC:DD:EE:FF",
        is_up=True,
    )
    hosts = hosts_for_adapter(adapter, max_hosts=10)
    assert adapter.ipv4 not in hosts
    assert len(hosts) == 10
    assert hosts[0] == "192.168.10.1"


def test_device_index_merges_by_ip_and_sources():
    idx = DeviceIndex("Ethernet")
    idx.upsert(ip="10.0.0.8", mac="00:1D:C1:00:00:01", source="ARP", rtt_ms=1.5, link_speed_mbps=1000)
    idx.upsert(
        ip="10.0.0.8",
        source="mDNS",
        hostname="StageBox",
        mdns={"type": "_ndi._tcp.local.", "name": "Cam"},
    )
    devices = idx.all()
    assert len(devices) == 1
    d = devices[0]
    assert d.hostname == "StageBox"
    assert d.mac == "00:1D:C1:00:00:01"
    assert "ARP" in d.discovery_sources
    assert "mDNS" in d.discovery_sources
    assert d.vendor and "Audinate" in d.vendor
    assert d.mdns
    assert d.rtt_ms == 1.5
    assert d.link_speed_mbps == 1000
