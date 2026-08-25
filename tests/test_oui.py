from app.oui import normalize_mac, vendor_from_mac


def test_normalize_mac_windows_dashes():
    assert normalize_mac("00-1d-c1-aa-bb-cc") == "00:1D:C1:AA:BB:CC"


def test_audinate_oui():
    assert "Audinate" in vendor_from_mac("00:1D:C1:12:34:56")


def test_blackmagic_oui():
    assert "Blackmagic" in vendor_from_mac("7C-2E-0D-00-00-01")


def test_unknown_and_local_admin():
    assert vendor_from_mac("02:00:00:00:00:01").startswith("本機管理")
    assert vendor_from_mac("00:11:22:33:44:55") == ""
