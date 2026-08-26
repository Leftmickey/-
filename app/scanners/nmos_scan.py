from __future__ import annotations

import json
import socket
from typing import Any
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen

NMOS_PATHS = [
    "/x-nmos/node/v1.3/self",
    "/x-nmos/node/v1.2/self",
    "/x-nmos/node/v1.1/self",
    "/x-nmos/node/v1.0/self",
]
NMOS_COLLECTION = ("devices", "sources", "flows", "senders", "receivers")
NMOS_PORTS = (3211, 80, 8080, 3210)


def _http_json(url: str, timeout: float = 1.2) -> Any | None:
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "AV-IP-Scanner/1.0"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(256 * 1024)
    except (URLError, HTTPError, TimeoutError, OSError, ValueError):
        return None
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        return None


def probe_nmos(ip: str, ports: tuple[int, ...] | None = None) -> dict[str, Any]:
    ports = ports or NMOS_PORTS
    for port in ports:
        for path in NMOS_PATHS:
            url = f"http://{ip}:{port}{path}"
            data = _http_json(url)
            if not isinstance(data, dict):
                continue
            version = path.split("/v")[-1].split("/")[0]
            base = f"http://{ip}:{port}/x-nmos/node/v{version}"
            result: dict[str, Any] = {
                "id": str(data.get("id") or ""),
                "label": str(data.get("label") or data.get("description") or ""),
                "href": str(data.get("href") or url),
                "version": version,
                "self": data,
            }
            for col in NMOS_COLLECTION:
                items = _http_json(f"{base}/{col}")
                if isinstance(items, list):
                    result[col] = items
            return result
    return {}


def parse_nmos_self(payload: dict[str, Any], href: str = "") -> dict[str, Any]:
    """單元測試用的精簡解析。"""
    return {
        "id": str(payload.get("id") or ""),
        "label": str(payload.get("label") or ""),
        "href": href or str(payload.get("href") or ""),
        "description": str(payload.get("description") or ""),
        "hostname": str(payload.get("hostname") or ""),
    }
