from __future__ import annotations

import os
import sys

import pytest


def test_gui_smoke_lists_nics():
    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        pytest.skip("沒有 DISPLAY，略過 GUI 測試")
    try:
        import tkinter  # noqa: F401
    except Exception:
        pytest.skip("未安裝 tkinter")

    from app.gui import ScannerApp

    app = ScannerApp()
    try:
        app.update_idletasks()
        assert app.winfo_exists()
        assert isinstance(app.adapters, list)
        # 操作：重新整理網卡、切換篩選、沒有裝置時匯出應提示
        app.refresh_adapters()
        app.av_only_var.set(True)
        app._reload_table()
        assert app.title()
        assert "AV over IP" in app.title()
    finally:
        app.destroy()
