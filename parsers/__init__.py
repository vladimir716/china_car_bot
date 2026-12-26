"""Парсеры каталога автомобилей."""
from config import DEMO_JSON_PATH

from .base import Car, CarParser
from .demo_parser import DemoParser

__all__ = ["Car", "CarParser", "DemoParser", "create_parser"]


def create_parser() -> CarParser:
    """Фабрика источника данных. Сейчас — демо-парсер (JSON).

    Чтобы подключить реальный источник, напишите класс-наследник CarParser
    и верните его здесь.
    """
    return DemoParser(json_path=DEMO_JSON_PATH)
