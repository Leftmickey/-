from __future__ import annotations

import os
import sys

import pytest


def test_gui_smoke_lists_nics(monkeypatch):
    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        pytest.skip("沒有 DISPLAY，略過 GUI 測試")
    try:
        import tkinter  # noqa: F401
    except Exception:
        pytest.skip("未安裝 tkinter")

    from app.avoip import classify_device
    from app.gui import ScannerApp
    from app.models import NetworkDevice

    monkeypatch.setattr("app.gui.load_settings", lambda: {})
    monkeypatch.setattr("app.gui.save_settings", lambda _data: None)

    app = ScannerApp()
    try:
        app.update_idletasks()
        assert app.winfo_exists()
        assert isinstance(app.adapters, list)
        app.refresh_adapters()
        dante = classify_device(
            NetworkDevice(
                ip="192.168.10.30",
                mac="00:1D:C1:00:11:22",
                hostname="Console-Stage",
                vendor="Audinate (Dante)",
                nic_name="eth0",
                discovery_sources=["ARP", "mDNS"],
                link_speed_mbps=1000,
                rtt_ms=1.0,
                mdns=[{"name": "Console._netaudio-cmc._udp.local.", "type": "_netaudio-cmc._udp.local.", "port": 4440}],
            )
        )
        plain = NetworkDevice(ip="192.168.10.1", mac="00:11:22:33:44:55", hostname="gw", discovery_sources=["ARP"])
        app.devices = [dante, plain]
        app.av_only_var.set(False)
        app._reload_table()
        rows = app.tree.get_children()
        assert len(rows) == 2
        values = app.tree.item(rows[0])["values"]
        cols = app.tree["columns"]
        row = dict(zip(cols, values))
        assert row["ip"] == "192.168.10.30"
        assert "Dante" in str(row["av"])
        assert str(row["web"]).startswith("http://")
        assert "Gbps" in str(row["speed"])
        app.av_only_var.set(True)
        app._reload_table()
        assert len(app.tree.get_children()) == 1
        assert "AV over IP" in app.title()
        av_panel = app.av_text.get("1.0", "end")
        assert "Dante" in av_panel
        general = app.general_text.get("1.0", "end")
        assert "http://" in general
        app.set_font_size(16)
        assert app.font_size == 16
        app.set_font_size(9)
        assert app.font_size == 9
        opened: list[str] = []
        monkeypatch.setattr("app.gui.webbrowser.open", lambda url: opened.append(url))
        app.open_selected_webpage()
        assert opened
        assert opened[0].startswith("http://")
    finally:
        app.destroy()
