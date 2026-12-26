"""Демо-парсер: каталог из JSON-файла, работает без внешних API.

Данные берутся из parsers/data/demo_cars.json либо из файла, указанного
в переменной окружения DEMO_JSON_PATH. Формат файла — JSON-список объектов
с полями модели Car (см. parsers/base.py).
"""
import json
from pathlib import Path
from typing import List, Optional, Union

from .base import Car, CarParser

DEFAULT_JSON = Path(__file__).parent / "data" / "demo_cars.json"


class DemoParser(CarParser):
    name = "demo"

    def __init__(self, json_path: Optional[Union[str, Path]] = None) -> None:
        self._json_path = Path(json_path) if json_path else DEFAULT_JSON
        self._cars: List[Car] = []

    def _load(self) -> List[Car]:
        path = Path(self._json_path)
        if not path.exists():
            raise FileNotFoundError(f"Каталог не найден: {path}")
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError(f"Каталог должен быть JSON-списком объектов: {path}")
        return [Car(**item) for item in raw]

    async def get_cars(self) -> List[Car]:
        if not self._cars:
            self._cars = self._load()
        return self._cars
