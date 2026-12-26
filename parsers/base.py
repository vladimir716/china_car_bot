"""Базовые классы: модель автомобиля и интерфейс парсера."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Car:
    """Автомобиль из каталога. Названия и характеристики — на китайском,
    переводом занимается services.translator."""

    id: str
    brand_cn: str
    model_cn: str
    name_cn: str
    price_cny: float
    fuel_type: str = "hybrid"          # ev | hybrid | petrol | diesel
    engine_cc: Optional[int] = None    # объём ДВС, см³ (у электромобилей None)
    power_hp: Optional[int] = None     # мощность, л.с.
    year: int = 2025
    specs: Dict[str, str] = field(default_factory=dict)  # характеристика → значение
    image_url: Optional[str] = None
    source_url: Optional[str] = None
    russia_price_rub: Optional[float] = None  # ориентир цены в РФ (для сравнения)


class CarParser(ABC):
    """Интерфейс источника данных об автомобилях."""

    name = "base"

    @abstractmethod
    async def get_cars(self) -> List[Car]:
        """Вернуть весь каталог."""

    async def get_car(self, car_id: str) -> Optional[Car]:
        for car in await self.get_cars():
            if car.id == car_id:
                return car
        return None
