"""Парсер Che168 (www.che168.com) — объявления о продаже б/у авто.

Сайт защищён антиботом: отдаёт страницу-челлендж со скриптом, который
вычисляет куки __tst_status и EO_Bot_Ssid. Скрипт статический — значения
извлекаются регулярками и подставляются в сессию.

Внимание: che168 нестабилен из-за рубежа (обрывы TLS, возможная смена
челленджа). Парсер best-effort: при неудаче поднимается FetchError,
и бот помечает источник недоступным, не падая. Для стабильной работы
в проде задайте PROXY_URL (китайский прокси) в .env.
"""
import asyncio
import re
from typing import List, Optional

from .base import Car, CarFilters, CarParser
from .http_client import FetchError, HttpFetcher

HOME_URL = "https://www.che168.com/"
# Общий список б/у авто (все марки); страницы пагинации: ?pvareaid=102845
LIST_URL = "https://www.che168.com/china/"

# Кандидатные разметки карточек (сайт менял вёрстку; пробуем по очереди)
_CARD_PATTERNS = (
    # <h3 class="card-title"><a>машина</a></h3> + <span class="card-price"><b>12.3万</b>
    re.compile(
        r'<h3[^>]*>\s*<a[^>]*>\s*([^<]+?)\s*</a>\s*</h3>.*?'
        r'<span class="card-price"[^>]*>.*?([\d.]+)万',
        re.S,
    ),
    # <a class="carinfo" ...><h3 class="carinfo-tit">машина</h3> ... <div class="cards-price-box"><i>12.3</i>万
    re.compile(
        r'<h3 class="carinfo-tit"[^>]*>\s*([^<]+?)\s*</h3>.*?'
        r'cards-price-box[^>]*>.*?<i>([\d.]+)</i>',
        re.S,
    ),
)
_YEAR_RE = re.compile(r"(\d{4})年")
_MILEAGE_RE = re.compile(r"([\d.]+)万公里")


class Che168Parser(CarParser):
    name = "che168"

    def __init__(self, fetcher: Optional[HttpFetcher] = None) -> None:
        self._fetcher = fetcher or HttpFetcher()
        self._bootstrapped = False

    # ------------------------------------------------------------- антибот
    def _bootstrap(self) -> None:
        """Получить куки из челленджа (значения вычисляются скриптом).

        Числа в скрипте меняются при каждой выдаче, поэтому извлекаем их
        динамически: статус = конкатенация трёх чисел из var e={...},
        ssid = число из вызова t(..., NNN).
        """
        if self._bootstrapped:
            return
        html = self._fetcher.get(HOME_URL)
        obj_match = re.search(r"var e=\{(.*)\}", html, re.S)
        if not obj_match:
            raise FetchError("che168: не удалось разобрать антибот-скрипт")
        numbers = re.findall(r"[A-Za-z_$]+:(\d{6,})", obj_match.group(1))
        if len(numbers) < 3:
            raise FetchError("che168: антибот-скрипт изменился, обновите парсер")
        status = "".join(numbers[0:3])
        ssid_match = re.search(r"\]\(t,(\d+)\)", html)
        if not ssid_match:
            raise FetchError("che168: не найден ssid в антибот-скрипте")
        self._fetcher.session.cookies.set("__tst_status", status, domain=".che168.com")
        self._fetcher.session.cookies.set("EO_Bot_Ssid", ssid_match.group(1),
                                          domain=".che168.com")
        self._bootstrapped = True

    # ------------------------------------------------------------------ API
    def parse_list_page(self, html: str) -> List[Car]:
        cars: List[Car] = []
        for pattern in _CARD_PATTERNS:
            for name, price_wan in pattern.findall(html):
                if not name.strip():
                    continue
                cars.append(Car(
                    id=f"che168-{abs(hash((name, price_wan))) % 10**9}",
                    brand_cn="", model_cn=name.strip(), name_cn=name.strip(),
                    price_cny=float(price_wan) * 10_000,
                    fuel_type="petrol",
                    source_url=LIST_URL,
                    source_name=self.name,
                ))
            if cars:
                break
        return cars

    async def fetch_list(self, page: int = 1) -> List[Car]:
        self._bootstrap()
        html = await asyncio.to_thread(
            self._fetcher.get, LIST_URL,
            {"pvareaid": 102845, "page": page} if page > 1 else {"pvareaid": 102845})
        return self.parse_list_page(html)

    async def get_cars(self) -> List[Car]:
        try:
            return await self.fetch_list()
        except FetchError:
            return []

    async def search(self, filters: CarFilters) -> List[Car]:
        cars = await self.get_cars()
        return [c for c in cars if filters.matches(c)][: filters.limit]
