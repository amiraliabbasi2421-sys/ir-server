"""
کلاینت API رسمی Virtualizor.

بر اساس بررسی واقعی پاسخ‌های API اکانت شما ساخته شده:
- act=listvs      → لیست خلاصه‌ی همه‌ی VPS ها (کلید 'vs')
- act=vpsmanage&vpsid=X → جزئیات کامل یک VPS (کلید 'info')

فیلدهایی که فعلاً در دسترس نیستن (نه اینکه اشتباه پیاده‌سازی شده باشن، بلکه در پاسخ
API این اکانت وجود نداشتن): درصد زنده‌ی CPU، و تاریخ انقضا/زمان باقی‌مونده (این دومی
احتمالاً باید بعداً از WHMCS گرفته بشه، چون Virtualizor خودش صورتحساب رو مدیریت نمی‌کنه).
"""
import ssl
from dataclasses import dataclass, field
from typing import Optional

import aiohttp

import config


@dataclass
class ServerSummary:
    vpsid: str
    name: str
    hostname: str
    space_gb: str = ""
    ram_mb: str = ""
    cores: str = ""
    bandwidth_gb: str = ""
    used_bandwidth_gb: str = ""
    suspended: bool = False


@dataclass
class ServerDetails:
    vpsid: str
    hostname: str = ""
    ip: str = ""
    status_text: str = ""
    ram_mb: str = ""
    cores: str = ""
    disk_total_gb: float = 0.0
    disk_used_gb: float = 0.0
    disk_percent: str = ""
    bandwidth_total_gb: float = 0.0
    bandwidth_used_gb: float = 0.0
    bandwidth_percent: float = 0.0
    raw: dict = field(default_factory=dict)


def _status_text(status_code) -> str:
    mapping = {1: "🟢 آنلاین", 0: "🔴 خاموش"}
    try:
        return mapping.get(int(status_code), f"نامشخص ({status_code})")
    except (TypeError, ValueError):
        return "نامشخص"


class VirtualizorClient:
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None

    async def start(self):
        # پورت 4083 ویرچوالایزر معمولاً گواهی self-signed داره
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        connector = aiohttp.TCPConnector(ssl=ssl_ctx)
        self._session = aiohttp.ClientSession(connector=connector)

    async def close(self):
        if self._session:
            await self._session.close()

    async def _call(self, act: str = "", extra: Optional[dict] = None) -> dict:
        params = {"api": "json", "apikey": config.VIRTUALIZOR_API_KEY, "apipass": config.VIRTUALIZOR_API_PASS}
        if act:
            params["act"] = act
        if extra:
            params.update(extra)
        async with self._session.get(f"{config.VIRTUALIZOR_BASE_URL}/index.php", params=params, timeout=20) as resp:
            return await resp.json(content_type=None)

    async def list_vps(self) -> list[ServerSummary]:
        data = await self._call("listvs")
        vs = data.get("vs", {})
        result = []
        for vpsid, v in vs.items():
            result.append(
                ServerSummary(
                    vpsid=str(vpsid),
                    name=v.get("vps_name", ""),
                    hostname=v.get("hostname", ""),
                    space_gb=v.get("space", ""),
                    ram_mb=v.get("ram", ""),
                    cores=v.get("cores", ""),
                    bandwidth_gb=v.get("bandwidth", ""),
                    used_bandwidth_gb=v.get("used_bandwidth", ""),
                    suspended=v.get("suspended") not in (None, "0", 0),
                )
            )
        return result

    async def get_vps_details(self, vpsid: str) -> ServerDetails:
        data = await self._call("vpsmanage", {"vpsid": vpsid})
        info = data.get("info", {})
        vps = info.get("vps", {})

        ip_list = info.get("ip") or []
        ip = ip_list[0] if ip_list else ""

        bw = info.get("bandwidth", {}) or {}
        bw_limit_mb = float(bw.get("limit") or 0)
        bw_used_mb = float(bw.get("used") or 0)
        bw_total_gb = bw_limit_mb / 1024
        bw_used_gb = bw_used_mb / 1024
        bw_percent = round((bw_used_gb / bw_total_gb) * 100, 1) if bw_total_gb else 0.0

        cached_disk = vps.get("cached_disk") or {}
        disk_info = cached_disk.get("disk", {}) if isinstance(cached_disk, dict) else {}
        try:
            disk_total_gb = float(disk_info.get("1K-blocks", 0)) / (1024 * 1024)
            disk_used_gb = float(disk_info.get("Used", 0)) / (1024 * 1024)
        except (TypeError, ValueError):
            disk_total_gb = disk_used_gb = 0.0
        disk_percent = disk_info.get("Use%", "")

        return ServerDetails(
            vpsid=str(vpsid),
            hostname=info.get("hostname", ""),
            ip=ip,
            status_text=_status_text(info.get("status")),
            ram_mb=vps.get("ram", ""),
            cores=vps.get("cores", ""),
            disk_total_gb=round(disk_total_gb, 2),
            disk_used_gb=round(disk_used_gb, 2),
            disk_percent=disk_percent,
            bandwidth_total_gb=round(bw_total_gb, 2),
            bandwidth_used_gb=round(bw_used_gb, 2),
            bandwidth_percent=bw_percent,
            raw=data,
        )
