"""Парсер PCauto (price.pcauto.com.cn) — каталог новых авто с ценами.

Страницы серий — SSR: имя серии (h1), диапазон цен «指导价» и карточки
соседних серий с ценами. Реальные данные, стабильный HTML.
"""
import asyncio
import re
from typing import List, Optional

from .base import Car, CarFilters, CarParser
from .http_client import FetchError, HttpFetcher

SERIES_URL = "https://price.pcauto.com.cn/sg{series_id}/"

# Популярные серии для стартового поиска (id из каталога PCauto)
DEFAULT_SERIES_IDS = ("2824", "99", "3524", "4550", "3745", "21172")

_CNY_WAN_RE = re.compile(r"([\d.]+)万")
_CARD_RE = re.compile(
    r'<div class="car-name"[^>]*>\s*<a[^>]*href="[^"]*sg(\d+)[^"]*"[^>]*>\s*([^<]+?)\s*</a>\s*</div>\s*<div class="car-price"[^>]*>\s*<div[^>]*>\s*([\d.\-]+万)',
    re.S,
)


class PcautoParser(CarParser):
    name = "pcauto"

    def __init__(self, fetcher: Optional[HttpFetcher] = None,
                 series_ids: tuple = DEFAULT_SERIES_IDS) -> None:
        self._fetcher = fetcher or HttpFetcher()
        self._series_ids = series_ids

    # ------------------------------------------------------------------ HTML
    def parse_series_page(self, html: str, series_id: str) -> List[Car]:
        """Разобрать страницу серии: сама серия + карточки соседних серий."""
        cars: List[Car] = []
        title = re.search(r"<title>([^<]+)</title>", html)
        h1 = re.search(r"<h1[^>]*>\s*([^<]+?)\s*</h1>", html)
        series_name = (h1.group(1) if h1 else
                       (title.group(1).split("】")[0].lstrip("【") if title else f"серия {series_id}"))
        price = re.search(r"指导价[^<]{0,60}?([\d.]+(?:-[\d.]+)?万)", html)
        price_min_cny = None
        if price:
            price_min_cny = round(float(price.group(1).split("-")[0]) * 10_000)
        if price_min_cny:
            cars.append(Car(
                id=f"pcauto-sg{series_id}",
                brand_cn="", model_cn=series_name, name_cn=series_name,
                price_cny=price_min_cny,
                fuel_type="petrol",
                source_url=SERIES_URL.format(series_id=series_id),
                source_name=self.name,
            ))
        for other_id, other_name, other_price in _CARD_RE.findall(html):
            if other_id == series_id:
                continue
            price_min = round(float(other_price.split("-")[0]) * 10_000)
            cars.append(Car(
                id=f"pcauto-sg{other_id}",
                brand_cn="", model_cn=other_name.strip(), name_cn=other_name.strip(),
                price_cny=price_min,
                fuel_type="petrol",
                source_url=SERIES_URL.format(series_id=other_id),
                source_name=self.name,
            ))
        return cars

    # ------------------------------------------------------------------ API
    async def fetch_series(self, series_id: str) -> List[Car]:
        html = await asyncio.to_thread(
            self._fetcher.get, SERIES_URL.format(series_id=series_id))
        return self.parse_series_page(html, series_id)

    async def get_cars(self) -> List[Car]:
        cars: List[Car] = []
        for sid in self._series_ids:
            try:
                cars.extend(await self.fetch_series(sid))
            except FetchError:
                continue
        return cars

    async def search(self, filters: CarFilters) -> List[Car]:
        cars = await self.get_cars()
        result = [c for c in cars if filters.matches(c)]
        return result[: filters.limit]
