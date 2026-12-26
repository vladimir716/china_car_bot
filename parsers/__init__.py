"""Парсеры каталога автомобилей.

Источники:
- autohome — предложения дилеров с ценами (JSONP API самого сайта);
- pcauto   — каталог новых авто с ценами (SSR-страницы серий);
- che168   — объявления б/у (антибот-куки, best-effort, при недоступности
             помечается статусом и пропускается);
- demo     — встроенный JSON-каталог (запасной источник).
"""
from config import (AUTOHOME_SERIES_EXTRA, DEMO_JSON_PATH, PC_BASE_SERIES,
                    PROXY_URL)

from .autohome_parser import AutohomeParser
from .base import Car, CarFilters, CarParser
from .che168_parser import Che168Parser
from .demo_parser import DemoParser
from .http_client import HttpFetcher
from .multi import MultiSiteParser
from .pcauto_parser import PcautoParser

__all__ = [
    "Car", "CarFilters", "CarParser", "HttpFetcher", "FetchError",
    "AutohomeParser", "PcautoParser", "Che168Parser", "DemoParser",
    "MultiSiteParser", "create_parser", "create_search_parser",
]

from .http_client import FetchError  # noqa: E402  (переэкспорт после импорта)


def create_parser() -> CarParser:
    """Основной источник каталога для бота (демо-каталог)."""
    return DemoParser(json_path=DEMO_JSON_PATH)


def create_search_parser() -> MultiSiteParser:
    """Агрегатор реальных источников для поиска по фильтрам."""
    fetcher = HttpFetcher(proxy_url=PROXY_URL or None)
    return MultiSiteParser([
        AutohomeParser(fetcher=fetcher,
                       series_map=AUTOHOME_SERIES_EXTRA or None),
        PcautoParser(fetcher=fetcher, series_ids=PC_BASE_SERIES),
        Che168Parser(fetcher=fetcher),
    ])
