"""Агрегатор: параллельный поиск по всем реальным источникам + статусы."""
import asyncio
from typing import Dict, List, Tuple

from .base import Car, CarFilters, CarParser
from .http_client import FetchError


async def _safe_search(parser: CarParser, filters: CarFilters) -> Tuple[str, List[Car], str]:
    """(имя источника, машины, статус) — ошибка не роняет общий поиск."""
    try:
        cars = await parser.search(filters)
        return parser.name, cars, "ok" if cars else "пусто"
    except FetchError as exc:
        return parser.name, [], f"недоступен ({exc})"
    except NotImplementedError:
        return parser.name, [], "не поддерживается"
    except Exception as exc:  # защита от любых сюрпризов сети
        return parser.name, [], f"ошибка ({type(exc).__name__})"


class MultiSiteParser:
    """Поиск сразу по нескольким источникам, дедупликация по цене+имени."""

    def __init__(self, parsers: List[CarParser]) -> None:
        self._parsers = parsers

    async def search(self, filters: CarFilters) -> Tuple[List[Car], Dict[str, str]]:
        results = await asyncio.gather(
            *[_safe_search(p, filters) for p in self._parsers])
        cars: List[Car] = []
        seen = set()
        for _, found, _ in results:
            for car in found:
                key = (round(car.price_cny), car.name_cn.strip())
                if key not in seen:
                    seen.add(key)
                    cars.append(car)
        cars.sort(key=lambda c: c.price_cny)
        statuses = {name: status for name, _, status in results}
        return cars[: filters.limit * len(self._parsers)], statuses
