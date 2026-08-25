from __future__ import annotations

import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event

from app.avoip import tcp_ports_to_probe


def _probe_port(ip: str, port: int, timeout: float = 0.35) -> tuple[int, str] | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((ip, port))
        banner = ""
        if port in {80, 8080, 8000, 443, 554, 8554, 3211}:
            try:
                if port in {554, 8554}:
                    sock.sendall(b"OPTIONS rtsp://localhost/ RTSP/1.0\r\nCSeq: 1\r\n\r\n")
                elif port != 443:
                    sock.sendall(b"HEAD / HTTP/1.0\r\nHost: localhost\r\n\r\n")
                sock.settimeout(0.4)
                banner = sock.recv(256).decode("utf-8", "replace").replace("\r", " ").replace("\n", " ").strip()
            except OSError:
                banner = ""
        return port, banner
    except OSError:
        return None
    finally:
        sock.close()


def probe_av_ports(
    ip: str,
    ports: list[int] | None = None,
    cancel: Event | None = None,
) -> dict[int, str]:
    cancel = cancel or Event()
    ports = ports or tcp_ports_to_probe()
    found: dict[int, str] = {}
    with ThreadPoolExecutor(max_workers=min(8, len(ports) or 1)) as pool:
        futs = {pool.submit(_probe_port, ip, p): p for p in ports}
        for fut in as_completed(futs):
            if cancel.is_set():
                break
            try:
                result = fut.result()
            except Exception:
                continue
            if result:
                found[result[0]] = result[1]
    return found
