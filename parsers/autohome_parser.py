"""Парсер Autohome (car.autohome.com.cn) — предложения дилеров с ценами.

Источник данных — JSONP-эндпоинт, который использует сам сайт:
    carif.api.autohome.com.cn/dealer/LoadDealerPrice.ashx
Возвращает комплектации с ценой дилера (Price), MSRP (OriginalPrice) и городом.
Названия комплектаций и двигатели берутся со страницы серии (SSR-разметка).
"""
import asyncio
import json
import re
from typing import Dict, List, Optional, Tuple

from .base import Car, CarFilters, CarParser
from .http_client import FetchError, HttpFetcher

DEALER_API = "https://carif.api.autohome.com.cn/dealer/LoadDealerPrice.ashx"
SERIES_PAGE = "https://car.autohome.com.cn/price/series-{series_id}.html"

# Популярные серии (seriesId) для стартового поиска; словарь можно расширять
# через AUTOHOME_SERIES в .env / config.py
DEFAULT_SERIES = {
    "奥迪A6L": 18,
    "大众迈腾": 1356,
    "奥迪A4L": 692,
    "宝马3系": 66,
    "奔驰E级": 197,
    "本田雅阁": 78,
    "丰田凯美瑞": 110,
    "比亚迪宋PLUS": 4912,
}

_INTERVAL_RE = re.compile(
    r'<div class="interval01-title[^"]*"[^>]*>.*?'
    r'<span class="interval01-list-cars-text">\s*([^<]+?)\s*</span>.*?'
    r'<ul class="interval01-list">(.*?)</ul>',
    re.S,
)
_ITEM_RE = re.compile(
    r'<li\b[^>]*data-value\s*=\s*["\']?(\d+)["\']?[^>]*>.*?'
    r'<a[^>]*href="[^"]*"[^>]*>\s*([^<]+?)\s*</a>',
    re.S,
)


def _extract_jsonp(text: str) -> dict:
    """Ответ вида LoadDealerPrice({...}); или чистый JSON {...}."""
    text = text.strip()
    if text.startswith("{"):
        return json.loads(text)
    start = text.find("(")
    end = text.rfind(")")
    if start < 0 or end <= start:
        raise FetchError("autohome: неожиданный формат JSONP")
    return json.loads(text[start + 1:end])


def parse_series_trims(html: str) -> Tuple[str, List[Tuple[int, str, str]]]:
    """Из страницы серии: (название серии, [(specId, комплектация, двигатель)])."""
    title = re.search(r"<title>([^<]+)</title>", html)
    series_name = ""
    if title:
        m = re.search(r"【([^】]+)】", title.group(1))
        if m:
            series_name = m.group(1)
    trims: List[Tuple[int, str, str]] = []
    for engine, body in _INTERVAL_RE.findall(html):
        for spec_id, trim_name in _ITEM_RE.findall(body):
            trims.append((int(spec_id), trim_name.strip(), engine.strip()))
    if not trims:  # запасная стратегия: любые <li data-value>
        for spec_id, trim_name in _ITEM_RE.findall(html):
            trims.append((int(spec_id), trim_name.strip(), ""))
    return series_name, trims


class AutohomeParser(CarParser):
    name = "autohome"

    def __init__(self, fetcher: Optional[HttpFetcher] = None,
                 series_map: Optional[Dict[str, int]] = None,
                 city_id: int = 110100) -> None:
        self._fetcher = fetcher or HttpFetcher()
        merged = dict(DEFAULT_SERIES)
        if series_map:
            merged.update(series_map)
        self._series_map = merged
        self._city_id = city_id

    # ------------------------------------------------------------------ API
    def fetch_dealer_prices(self, series_id: int) -> List[dict]:
        text = self._fetcher.get(
            DEALER_API,
            params={"type": 1, "seriesid": series_id, "jsonp": "_callback",
                    "jsonpCallback": "LoadDealerPrice", "city": self._city_id},
            headers={"Referer": SERIES_PAGE.format(series_id=series_id)},
        )
        data = _extract_jsonp(text)
        body = data.get("body") or {}
        return body.get("item") or []

    def build_cars(self, series_id: int, series_name: str,
                   items: List[dict], trims: Dict[int, Tuple[str, str]]) -> List[Car]:
        cars: List[Car] = []
        for item in items:
            spec_id = item.get("SpecId")
            trim_name, engine = trims.get(spec_id, ("", ""))
            name = f"{series_name} {trim_name}".strip()
            specs = {}
            if engine:
                specs["发动机"] = engine
            if item.get("CityName"):
                specs["城市"] = item.get("CityName")
            cars.append(Car(
                id=f"autohome-s{series_id}-{spec_id}",
                brand_cn="", model_cn=trim_name or series_name, name_cn=name,
                price_cny=float(item.get("Price") or item.get("MinPrice") or 0),
                fuel_type="petrol",
                source_url=item.get("Url") or SERIES_PAGE.format(series_id=series_id),
                source_name=self.name,
                specs=specs,
            ))
        return cars

    async def fetch_series(self, series_id: int, series_name: str) -> List[Car]:
        html, items = await asyncio.gather(
            asyncio.to_thread(self._fetcher.get,
                              SERIES_PAGE.format(series_id=series_id),
                              None,
                              {"Referer": "https://car.autohome.com.cn/"}),
            asyncio.to_thread(self.fetch_dealer_prices, series_id),
        )
        page_name, trims = parse_series_trims(html)
        name = series_name or page_name
        trim_map = {sid: (t, e) for sid, t, e in trims}
        return self.build_cars(series_id, name, items, trim_map)

    async def get_cars(self) -> List[Car]:
        cars: List[Car] = []
        for series_name, sid in self._series_map.items():
            try:
                cars.extend(await self.fetch_series(sid, series_name))
            except FetchError:
                continue
        return cars

    async def search(self, filters: CarFilters) -> List[Car]:
        cars = await self.get_cars()
        return [c for c in cars if filters.matches(c)][: filters.limit]
