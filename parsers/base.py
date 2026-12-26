"""Базовые классы: модель автомобиля, фильтры поиска и интерфейс парсера."""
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
    mileage_km: Optional[int] = None   # пробег, км (для б/у)
    specs: Dict[str, str] = field(default_factory=dict)  # характеристика → значение
    image_url: Optional[str] = None
    source_url: Optional[str] = None
    source_name: str = ""              # откуда получено (autohome / pcauto / che168)
    russia_price_rub: Optional[float] = None  # ориентир цены в РФ (для сравнения)


@dataclass
class CarFilters:
    """Фильтры поиска: марка, модель, год, пробег, цена.

    brand/model — подстроки названия (китайские или латиница).
    Цены — в юанях; год/пробег применяются там, где источник их отдаёт,
    в остальных случаях фильтрация выполняется на стороне бота.
    """

    brand: Optional[str] = None
    model: Optional[str] = None
    year_from: Optional[int] = None
    year_to: Optional[int] = None
    mileage_max_km: Optional[int] = None
    price_min_cny: Optional[float] = None
    price_max_cny: Optional[float] = None
    limit: int = 20

    def summary_ru(self) -> str:
        parts = []
        if self.brand:
            parts.append(f"марка: {self.brand}")
        if self.model:
            parts.append(f"модель: {self.model}")
        if self.year_from or self.year_to:
            parts.append(f"год: {self.year_from or '…'}-{self.year_to or '…'}")
        if self.mileage_max_km:
            parts.append(f"пробег до {self.mileage_max_km:,} км".replace(",", " "))
        if self.price_min_cny or self.price_max_cny:
            parts.append(f"цена: {self.price_min_cny or 0:g}-{self.price_max_cny or '∞'} ¥")
        return ", ".join(parts) or "без фильтров"

    def matches(self, car: Car) -> bool:
        name = f"{car.brand_cn} {car.model_cn} {car.name_cn}".lower()
        if self.brand and self.brand.lower() not in name:
            return False
        if self.model and self.model.lower() not in name:
            return False
        if self.year_from and car.year < self.year_from:
            return False
        if self.year_to and car.year > self.year_to:
            return False
        if self.mileage_max_km and car.mileage_km and car.mileage_km > self.mileage_max_km:
            return False
        if self.price_min_cny and car.price_cny < self.price_min_cny:
            return False
        if self.price_max_cny and car.price_cny > self.price_max_cny:
            return False
        return True


class CarParser(ABC):
    """Интерфейс источника данных об автомобилях."""

    name = "base"

    @abstractmethod
    async def get_cars(self) -> List[Car]:
        """Вернуть весь каталог (для демо-источника)."""

    async def search(self, filters: CarFilters) -> List[Car]:
        """Поиск по фильтрам. Источники без поддержки поиска поднимают
        NotImplementedError — бот обрабатывает это как «источник недоступен»."""
        raise NotImplementedError(f"{self.name}: поиск не поддерживается")

    async def get_car(self, car_id: str) -> Optional[Car]:
        for car in await self.get_cars():
            if car.id == car_id:
                return car
        return None
