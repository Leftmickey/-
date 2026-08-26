from __future__ import annotations

import json
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from app import __version__
from app.discovery import discover
from app.models import NetworkAdapter, NetworkDevice
from app.nic import list_adapters
from app.settings import DEFAULT_FONT, MAX_FONT, MIN_FONT, clamp_font_size, load_settings, save_settings
from app.speed import device_speed_text
from app.webpages import preferred_web_url, web_urls_for_device


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            from ctypes import windll

            windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _pick_font() -> tuple[str, int]:
    if sys.platform == "win32":
        return ("Microsoft JhengHei UI", 10)
    return ("WenQuanYi Micro Hei", 10)


def _platform_label() -> str:
    if sys.platform == "win32":
        return "Windows 11 ／ Python"
    return f"Python（開發於 {sys.platform}，目標系統為 Windows 11）"


# Windows 11 風格深色主題
BG = "#1f1f1f"
BG_PANEL = "#2b2b2b"
BG_INPUT = "#333333"
FG = "#f3f3f3"
FG_DIM = "#b3b3b3"
ACCENT = "#60cdff"
ACCENT_2 = "#0078d4"
ROW_AV = "#163a2a"
ROW_ALT = "#262626"
BORDER = "#3f3f3f"


class ScannerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"網路卡 AV over IP 裝置探索器  v{__version__}")
        self.geometry("1280x780")
        self.minsize(980, 620)
        self.configure(bg=BG)
        self.adapters: list[NetworkAdapter] = []
        self.devices: list[NetworkDevice] = []
        self._device_by_iid: dict[str, NetworkDevice] = {}
        self._scan_thread: threading.Thread | None = None
        self._cancel = threading.Event()
        self._font_family = _pick_font()[0]
        saved = load_settings()
        self.font_size = clamp_font_size(saved.get("font_size", DEFAULT_FONT))
        self._font = (self._font_family, self.font_size)
        self._style = ttk.Style(self)
        self._build_style()
        self._build_ui()
        self._apply_fonts()
        self.refresh_adapters()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_style(self) -> None:
        try:
            self._style.theme_use("clam")
        except tk.TclError:
            pass
        self._apply_fonts()

    def _apply_fonts(self) -> None:
        size = self.font_size
        family = self._font_family
        self._font = (family, size)
        style = self._style
        header_size = max(size + 5, 14)
        row_h = max(26, int(size * 2.5))
        pad = max(4, size // 2)
        style.configure(".", background=BG, foreground=FG, font=self._font)
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=BG_PANEL)
        style.configure("TLabel", background=BG, foreground=FG, font=self._font)
        style.configure("Dim.TLabel", background=BG, foreground=FG_DIM, font=self._font)
        style.configure("Panel.TLabel", background=BG_PANEL, foreground=FG, font=self._font)
        style.configure("Header.TLabel", background=BG, foreground=ACCENT, font=(family, header_size, "bold"))
        style.configure("TButton", background=BG_INPUT, foreground=FG, padding=pad, font=self._font)
        style.map("TButton", background=[("active", ACCENT_2)])
        style.configure("Accent.TButton", background=ACCENT_2, foreground="#ffffff", padding=pad, font=self._font)
        style.map("Accent.TButton", background=[("active", ACCENT)])
        style.configure("TCombobox", fieldbackground=BG_INPUT, background=BG_INPUT, foreground=FG, font=self._font)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=BG_INPUT, foreground=FG, padding=(12, 6), font=self._font)
        style.map("TNotebook.Tab", background=[("selected", ACCENT_2)], foreground=[("selected", "#ffffff")])
        style.configure(
            "Treeview",
            background=BG_PANEL,
            foreground=FG,
            fieldbackground=BG_PANEL,
            rowheight=row_h,
            borderwidth=0,
            font=self._font,
        )
        style.configure("Treeview.Heading", background=BG_INPUT, foreground=FG, relief="flat", font=self._font)
        style.map("Treeview", background=[("selected", ACCENT_2)], foreground=[("selected", "#ffffff")])
        style.configure("TCheckbutton", background=BG, foreground=FG, font=self._font)
        style.configure("TSeparator", background=BORDER)
        style.configure("Status.TLabel", background="#151515", foreground=FG_DIM, font=self._font)
        style.configure("TLabelframe", background=BG_PANEL, foreground=FG)
        style.configure("TLabelframe.Label", background=BG_PANEL, foreground=ACCENT, font=self._font)
        style.configure(
            "TSpinbox",
            fieldbackground=BG_INPUT,
            background=BG_INPUT,
            foreground=FG,
            arrowsize=max(12, size + 2),
            padding=3,
            font=self._font,
        )
        for widget in getattr(self, "_text_widgets", []):
            widget.configure(font=(family, size))
        if hasattr(self, "font_size_var"):
            self.font_size_var.set(str(size))

    def _change_font(self, delta: int) -> None:
        self.set_font_size(self.font_size + delta)

    def set_font_size(self, size: int) -> None:
        new_size = clamp_font_size(size)
        if new_size == self.font_size and hasattr(self, "_text_widgets"):
            self._apply_fonts()
            return
        self.font_size = new_size
        self._apply_fonts()
        try:
            save_settings({"font_size": self.font_size})
        except OSError:
            pass


    def _build_ui(self) -> None:
        header = ttk.Frame(self)
        header.pack(fill="x", padx=16, pady=(12, 6))
        ttk.Label(header, text="網路卡 · 區網裝置 · AV over IP", style="Header.TLabel").pack(side="left")
        font_bar = ttk.Frame(header)
        font_bar.pack(side="right")
        ttk.Label(font_bar, text=_platform_label(), style="Dim.TLabel").pack(side="right", padx=(12, 0))
        ttk.Button(font_bar, text="A+", width=3, command=lambda: self._change_font(1)).pack(side="right", padx=2)
        self.font_size_var = tk.StringVar(value=str(self.font_size))
        ttk.Label(font_bar, textvariable=self.font_size_var, width=3, anchor="center").pack(side="right")
        ttk.Button(font_bar, text="A-", width=3, command=lambda: self._change_font(-1)).pack(side="right", padx=2)
        ttk.Label(font_bar, text="字體", style="Dim.TLabel").pack(side="right", padx=(0, 6))

        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=16, pady=6)
        bar.columnconfigure(1, weight=1)
        ttk.Label(bar, text="選擇網路卡").grid(row=0, column=0, sticky="w")
        self.nic_var = tk.StringVar()
        self.nic_combo = ttk.Combobox(bar, textvariable=self.nic_var, state="readonly")
        self.nic_combo.grid(row=0, column=1, sticky="ew", padx=8)
        self.nic_combo.bind("<<ComboboxSelected>>", lambda _e: self._show_nic_info())
        btns = ttk.Frame(bar)
        btns.grid(row=0, column=2, sticky="e")
        ttk.Button(btns, text="重新整理網卡", command=self.refresh_adapters).pack(side="left", padx=3)
        self.scan_btn = ttk.Button(btns, text="搜尋裝置", style="Accent.TButton", command=self.start_scan)
        self.scan_btn.pack(side="left", padx=3)
        self.stop_btn = ttk.Button(btns, text="停止", command=self.stop_scan, state="disabled")
        self.stop_btn.pack(side="left", padx=3)
        self.web_btn = ttk.Button(btns, text="開啟網頁", command=self.open_selected_webpage, state="disabled")
        self.web_btn.pack(side="left", padx=3)
        ttk.Button(btns, text="匯出 JSON", command=self.export_json).pack(side="left", padx=3)

        opt = ttk.Frame(self)
        opt.pack(fill="x", padx=16, pady=(0, 6))
        ttk.Label(opt, text="探索秒數", style="Dim.TLabel").pack(side="left")
        self.timeout_var = tk.IntVar(value=8)
        ttk.Spinbox(opt, from_=3, to=30, textvariable=self.timeout_var, width=6).pack(side="left", padx=(8, 16))
        self.ping_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Ping／ARP 掃描子網", variable=self.ping_var).pack(side="left", padx=10)
        self.av_only_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="僅顯示 AV over IP 裝置", variable=self.av_only_var, command=self._reload_table).pack(
            side="left", padx=10
        )

        self.nic_info = ttk.Label(self, text="尚未選擇網路卡", style="Dim.TLabel", justify="left")
        self.nic_info.pack(fill="x", padx=16, pady=(0, 8))

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=16, pady=4)

        left = ttk.Frame(body, style="Panel.TFrame")
        right = ttk.Frame(body, style="Panel.TFrame")
        body.add(left, weight=3)
        body.add(right, weight=2)

        ttk.Label(left, text="已發現的網路裝置", style="Panel.TLabel").pack(anchor="w", padx=8, pady=6)
        columns = ("ip", "speed", "web", "mac", "hostname", "vendor", "av", "source")
        self.tree = ttk.Treeview(
            left,
            columns=columns,
            displaycolumns=columns,
            show="headings",
            selectmode="browse",
        )
        headings = {
            "ip": "IP 位址",
            "speed": "連線速度",
            "mac": "MAC",
            "hostname": "主機名稱",
            "vendor": "廠商",
            "av": "AV over IP",
            "source": "探索來源",
            "web": "網頁",
        }
        widths = {
            "ip": 120,
            "speed": 150,
            "web": 170,
            "mac": 130,
            "hostname": 160,
            "vendor": 140,
            "av": 130,
            "source": 100,
        }
        for col in columns:
            self.tree.heading(col, text=headings[col], command=lambda c=col: self._sort_by(c))
            self.tree.column(col, width=widths[col], minwidth=70, stretch=True, anchor="w")
        yscroll = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        yscroll.pack(side="right", fill="y", pady=(0, 8), padx=(0, 8))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._show_device())
        self.tree.bind("<Double-1>", lambda _e: self.open_selected_webpage())
        self.tree.bind("<Return>", lambda _e: self.open_selected_webpage())
        self.tree.bind("<Button-3>", self._on_tree_right_click)
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._on_tree_right_click)
        self.tree.tag_configure("av", background="#1c3d30", foreground=FG)
        self.tree.tag_configure("plain", background=BG_PANEL, foreground=FG)

        ttk.Label(right, text="裝置屬性", style="Panel.TLabel").pack(anchor="w", padx=8, pady=6)
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.general_text = self._make_text_tab("一般")
        self.av_text = self._make_text_tab("AV over IP")
        self.raw_text = self._make_text_tab("原始資料")
        self._text_widgets = [self.general_text, self.av_text, self.raw_text]

        status = ttk.Frame(self)
        status.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar(value="就緒。請選擇網路卡後按「搜尋裝置」。雙擊裝置可開啟網頁。")
        ttk.Label(status, textvariable=self.status_var, style="Status.TLabel", anchor="w").pack(fill="x", ipady=6, padx=8)

        self._sort_col = ""
        self._sort_desc = False
        self.bind_all("<Control-plus>", lambda _e: self._change_font(1))
        self.bind_all("<Control-equal>", lambda _e: self._change_font(1))
        self.bind_all("<Control-minus>", lambda _e: self._change_font(-1))
        self.bind_all("<Control-KP_Add>", lambda _e: self._change_font(1))
        self.bind_all("<Control-KP_Subtract>", lambda _e: self._change_font(-1))
        self.bind_all("<Control-0>", lambda _e: self.set_font_size(DEFAULT_FONT))
        self.bind_all("<Control-MouseWheel>", self._on_ctrl_wheel)
        self.bind_all("<Control-Button-4>", lambda _e: self._change_font(1))
        self.bind_all("<Control-Button-5>", lambda _e: self._change_font(-1))

    def _make_text_tab(self, title: str) -> tk.Text:
        frame = ttk.Frame(self.nb, style="Panel.TFrame")
        self.nb.add(frame, text=title)
        text = tk.Text(
            frame,
            wrap="word",
            bg=BG_PANEL,
            fg=FG,
            insertbackground=FG,
            relief="flat",
            font=(self._font_family, self.font_size),
            padx=8,
            pady=8,
        )
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        text.configure(state="disabled")
        return text

    def _set_text(self, widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def refresh_adapters(self) -> None:
        try:
            self.adapters = list_adapters(include_down=True)
        except Exception as exc:
            messagebox.showerror("錯誤", f"讀取網路卡失敗：{exc}")
            return
        labels = [a.label() for a in self.adapters]
        self.nic_combo["values"] = labels
        if labels:
            current = self.nic_var.get()
            if current not in labels:
                self.nic_combo.current(0)
            self._show_nic_info()
            self.status_var.set(f"找到 {len(self.adapters)} 張網路卡")
        else:
            self.nic_var.set("")
            self.nic_info.configure(text="沒有可用的網路卡")
            self.status_var.set("找不到網路卡")

    def _selected_adapter(self) -> NetworkAdapter | None:
        label = self.nic_var.get()
        for adapter in self.adapters:
            if adapter.label() == label:
                return adapter
        return None

    def _show_nic_info(self) -> None:
        adapter = self._selected_adapter()
        if not adapter:
            self.nic_info.configure(text="尚未選擇網路卡")
            return
        speed = f"{adapter.speed_mbps} Mbps" if adapter.speed_mbps else "未知"
        desc = adapter.description or adapter.adapter_type or "—"
        lines = (
            f"名稱：{adapter.name}　　類型：{adapter.adapter_type or '—'}　　狀態：{'已連線' if adapter.is_up else '未連線'}\n"
            f"IPv4：{adapter.ipv4 or '—'}　　子網：{adapter.network or '—'}　　遮罩：{adapter.netmask or '—'}\n"
            f"MAC：{adapter.mac or '—'}　　連線速度：{speed}　　說明：{desc}"
        )
        self.nic_info.configure(text=lines)

    def start_scan(self) -> None:
        adapter = self._selected_adapter()
        if not adapter:
            messagebox.showwarning("請選擇網路卡", "請先選擇一張網路卡。")
            return
        if not adapter.ipv4:
            if not messagebox.askyesno("沒有 IPv4", "這張網卡沒有 IPv4，仍要進行被動探索（mDNS／SSDP／SAP）嗎？"):
                return
        if self._scan_thread and self._scan_thread.is_alive():
            return
        self.devices.clear()
        self._device_by_iid.clear()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self._set_text(self.general_text, "")
        self._set_text(self.av_text, "")
        self._set_text(self.raw_text, "")
        self.web_btn.configure(state="disabled")
        self._cancel.clear()
        self.scan_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status_var.set(f"正在透過「{adapter.name}」搜尋裝置…")
        timeout = max(3, int(self.timeout_var.get() or 8))
        ping = bool(self.ping_var.get())
        thread = threading.Thread(
            target=self._scan_worker,
            args=(adapter, timeout, ping),
            daemon=True,
        )
        self._scan_thread = thread
        thread.start()

    def stop_scan(self) -> None:
        self._cancel.set()
        self.status_var.set("正在停止探索…")

    def _scan_worker(self, adapter: NetworkAdapter, timeout: int, ping: bool) -> None:
        try:
            devices = discover(
                adapter,
                timeout=float(timeout),
                ping_sweep=ping,
                enrich=True,
                cancel=self._cancel,
                on_status=lambda msg: self.after(0, lambda m=msg: self.status_var.set(m)),
            )
            self.after(0, lambda: self._on_scan_done(devices, cancelled=self._cancel.is_set()))
        except Exception as exc:
            self.after(0, lambda: self._on_scan_error(exc))

    def _on_scan_done(self, devices: list[NetworkDevice], cancelled: bool) -> None:
        self.devices = devices
        self._reload_table()
        self.scan_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        av_count = sum(1 for d in devices if d.av.detected)
        prefix = "已停止。" if cancelled else "完成。"
        self.status_var.set(f"{prefix} 共 {len(devices)} 台裝置，其中 {av_count} 台具 AV over IP 屬性")

    def _on_scan_error(self, exc: Exception) -> None:
        self.scan_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.status_var.set("探索失敗")
        messagebox.showerror("探索失敗", str(exc))

    def _visible_devices(self) -> list[NetworkDevice]:
        if self.av_only_var.get():
            return [d for d in self.devices if d.av.detected]
        return list(self.devices)

    def _reload_table(self) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self._device_by_iid.clear()
        for idx, device in enumerate(self._visible_devices()):
            iid = f"dev-{idx}"
            tag = "av" if device.av.detected else "plain"
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    device.ip,
                    device_speed_text(device),
                    preferred_web_url(device) or "—",
                    device.mac,
                    device.hostname,
                    device.vendor,
                    device.av_summary(),
                    ", ".join(device.discovery_sources),
                ),
                tags=(tag,),
            )
            self._device_by_iid[iid] = device
        children = self.tree.get_children()
        if children:
            self.tree.selection_set(children[0])
            self._show_device()
        else:
            self.web_btn.configure(state="disabled")

    def _sort_by(self, col: str) -> None:
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = False
        mapping = {
            "ip": lambda d: d.ip or "",
            "mac": lambda d: d.mac or "",
            "hostname": lambda d: d.hostname or "",
            "vendor": lambda d: d.vendor or "",
            "av": lambda d: d.av_summary(),
            "source": lambda d: ",".join(d.discovery_sources),
            "web": lambda d: preferred_web_url(d),
            "speed": lambda d: d.link_speed_mbps or 0,
        }
        key = mapping[col]
        self.devices.sort(key=key, reverse=self._sort_desc)
        self._reload_table()

    def _show_device(self) -> None:
        sel = self.tree.selection()
        if not sel:
            self.web_btn.configure(state="disabled")
            return
        device = self._device_by_iid.get(sel[0])
        if not device:
            self.web_btn.configure(state="disabled")
            return
        self.web_btn.configure(state="normal")
        self._set_text(self.general_text, format_general(device))
        self._set_text(self.av_text, format_av(device))
        self._set_text(self.raw_text, json.dumps(device.to_dict(), ensure_ascii=False, indent=2))

    def export_json(self) -> None:
        if not self.devices:
            messagebox.showinfo("沒有資料", "請先搜尋裝置。")
            return
        path = filedialog.asksaveasfilename(
            title="匯出裝置清單",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        payload = {
            "adapter": (self._selected_adapter().to_dict() if self._selected_adapter() else {}),
            "devices": [d.to_dict() for d in self.devices],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        self.status_var.set(f"已匯出 {len(self.devices)} 台裝置 → {path}")

    def _on_ctrl_wheel(self, event) -> None:
        delta = int(getattr(event, "delta", 0) or 0)
        if delta > 0:
            self._change_font(1)
        elif delta < 0:
            self._change_font(-1)

    def _selected_device(self) -> NetworkDevice | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return self._device_by_iid.get(sel[0])

    def open_selected_webpage(self, url: str | None = None) -> None:
        device = self._selected_device()
        if not device:
            messagebox.showinfo("尚未選擇", "請先在清單中選擇一台裝置。")
            return
        urls = web_urls_for_device(device)
        target = url or (urls[0] if urls else "")
        if not target:
            messagebox.showinfo("沒有網頁", "這台裝置沒有可開啟的 HTTP／HTTPS 網址。")
            return
        webbrowser.open(target)
        self.status_var.set(f"已開啟 {target}")

    def _on_tree_right_click(self, event) -> None:
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
            self._show_device()
        device = self._selected_device()
        menu = tk.Menu(self, tearoff=0)
        if not device:
            menu.add_command(label="（尚未選擇裝置）", state="disabled")
        else:
            urls = web_urls_for_device(device)
            if not urls:
                menu.add_command(label="沒有可開啟的網頁", state="disabled")
            else:
                menu.add_command(label="開啟網頁", command=lambda: self.open_selected_webpage(urls[0]))
                if len(urls) > 1:
                    menu.add_separator()
                    for item in urls[:8]:
                        menu.add_command(label=item, command=lambda u=item: self.open_selected_webpage(u))
            menu.add_separator()
            menu.add_command(label="複製網址", command=lambda: self._copy_text(urls[0] if urls else device.ip))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _copy_text(self, text: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_var.set(f"已複製 {text}")

    def _on_close(self) -> None:
        self._cancel.set()
        self.destroy()


def format_general(device: NetworkDevice) -> str:
    ports = ", ".join(str(p) for p in device.open_ports) or "—"
    banners = "\n".join(f"  {k}: {v}" for k, v in device.banners.items()) or "  —"
    services = ", ".join(device.services) or "—"
    urls = web_urls_for_device(device)
    web_lines = "\n".join(f"  {u}" for u in urls) if urls else "  —"
    return "\n".join(
        [
            f"IP 位址：{device.ip or '—'}",
            f"MAC：{device.mac or '—'}",
            f"主機名稱：{device.hostname or '—'}",
            f"廠商（OUI）：{device.vendor or '未知'}",
            f"所屬網卡：{device.nic_name or '—'}",
            f"連線速度：{device_speed_text(device)}",
            f"探索來源：{', '.join(device.discovery_sources) or '—'}",
            f"開放的 AV／管理埠：{ports}",
            f"服務：{services}",
            "網頁（雙擊清單或按「開啟網頁」）：",
            web_lines,
            "",
            "回應摘要：",
            banners,
        ]
    )


def format_av(device: NetworkDevice) -> str:
    av = device.av
    if not av.detected:
        extra = []
        if device.mdns:
            extra.append(f"mDNS 服務 {len(device.mdns)} 筆（非 AV 協定）")
        if device.ssdp:
            extra.append(f"SSDP 回應 {len(device.ssdp)} 筆")
        hint = "\n".join(extra)
        return "未偵測到 AV over IP 協定。\n\n此裝置仍可能是一般電腦、路由器或印表機。\n" + hint

    lines = [
        f"偵測結果：是",
        f"協定：{' / '.join(av.protocols) or '—'}",
        f"角色：{av.role or '—'}",
        f"PTP 時鐘：{av.ptp_clock or '—'}",
        f"PTP Domain：{av.ptp_domain or '—'}",
        f"NMOS ID：{av.nmos_id or '—'}",
        f"NMOS 標籤：{av.nmos_label or '—'}",
        f"NMOS href：{av.nmos_href or '—'}",
        "",
        "備註：",
    ]
    lines.extend(f"  • {n}" for n in av.notes) if av.notes else lines.append("  —")
    lines.extend(["", "串流／工作階段："])
    if not av.streams:
        lines.append("  —")
    for i, stream in enumerate(av.streams, 1):
        lines.append(f"  [{i}] {stream.name or '(未命名)'}")
        lines.append(f"      方向：{stream.direction or '—'}　　媒體：{stream.media or '—'}")
        lines.append(
            f"      編碼：{stream.codec or '—'}　　取樣率：{stream.sample_rate or '—'}　　聲道：{stream.channels or '—'}"
        )
        if stream.bit_depth:
            lines.append(f"      位元深度：{stream.bit_depth}")
        if stream.video_format:
            lines.append(f"      視訊格式：{stream.video_format}")
        lines.append(f"      群播／連線：{stream.multicast or '—'}　　埠：{stream.port or '—'}")
        if stream.packet_time:
            lines.append(f"      ptime：{stream.packet_time} ms")
        if stream.ptp_clock:
            lines.append(f"      PTP：{stream.ptp_clock}  (domain {stream.ptp_domain or '—'})")
    if device.mdns:
        lines.extend(["", "mDNS 服務："])
        for rec in device.mdns:
            lines.append(f"  • {rec.get('name')}  ({rec.get('type')})  port={rec.get('port')}")
            props = rec.get("properties") or {}
            for k, v in list(props.items())[:12]:
                lines.append(f"      {k} = {v}")
    if device.sap:
        lines.extend(["", "SAP／SDP："])
        for rec in device.sap:
            parsed = rec.get("parsed") or {}
            lines.append(f"  • {parsed.get('name') or 'SDP'}")
            if rec.get("sdp"):
                lines.append("----- SDP -----")
                lines.append(str(rec["sdp"]).strip())
    return "\n".join(lines)


def main() -> None:
    _enable_dpi_awareness()
    app = ScannerApp()
    app.mainloop()
