"""Расчёт стоимости автомобиля «под ключ» при ввозе из Китая в РФ.

Схема расчёта (физлицо, личное пользование):
1. Цена авто в юанях × курс → ₽
2. Оформление и вывоз в Китае (фиксированные расходы)
3. Доставка Китай → РФ (фиксированная, автовоз/ж/д)
4. Таможенная пошлина (48% для ДВС/гибридов, 15% для ЭМ; минимум €/см³)
5. Акциз (₽/л.с. в зависимости от мощности)
6. Утилизационный сбор (по типу двигателя и возрасту)
7. СБКТС + ЭПТС + лаборатория (фиксированная)

Все ставки берутся из config.py и обновляются без правки этого файла.
"""
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import config
from parsers.base import Car


def format_money(value: float) -> str:
    """Сумма в рублях: «1 234 567 ₽»."""
    return f"{value:,.0f} ₽".replace(",", " ")


def format_cny(value: float) -> str:
    """Цена в юанях: «158 800 ¥»."""
    return f"{value:,.0f} ¥".replace(",", " ")


@dataclass
class CostBreakdown:
    """Разбивка стоимости «под ключ»."""
    car: Car
    age_years: int
    items: List[Tuple[str, float, str]]  # (статья, сумма ₽, пояснение)
    total: float
    russia_price_rub: Optional[float] = None
    savings: Optional[float] = None
    notes: List[str] = field(default_factory=list)


def _customs_duty(car: Car, price_rub: float, age_years: int) -> Tuple[float, str]:
    if age_years <= 3:
        rate = config.DUTY_RATE_EV if car.fuel_type == "ev" else config.DUTY_RATE_ICE
        duty = price_rub * rate
        min_eur_per_cc = config.DUTY_MIN_EUR_PER_CC.get(car.fuel_type, 0.0)
        if min_eur_per_cc and car.engine_cc:
            minimum = car.engine_cc * min_eur_per_cc * config.EUR_RATE
            if duty < minimum:
                return minimum, (
                    f"минимум {min_eur_per_cc:g} €/см³: "
                    f"{car.engine_cc} см³ × {config.EUR_RATE:g} ₽"
                )
        return duty, f"{rate * 100:.0f}% от стоимости"
    # 3–5 лет
    if car.fuel_type == "ev":
        duty = price_rub * config.DUTY_RATE_EV
        return duty, "электромобиль 3–5 лет: 15% от стоимости"
    per_cc = config.DUTY_EUR_PER_CC_AGED.get(car.fuel_type, 0.7)
    cc = car.engine_cc or 1500
    return cc * per_cc * config.EUR_RATE, f"{cc} см³ × {per_cc:g} €/см³"


def _accise(car: Car) -> float:
    hp = car.power_hp or 0
    for limit, rate in config.ACCISE_RATES:
        if hp <= limit:
            return hp * rate
    return 0.0


def _recycling_fee(car: Car, age_years: int) -> float:
    table = config.RECYCLING_FEE if age_years <= 3 else config.RECYCLING_FEE_AGED
    if car.fuel_type == "ev":
        return table["ev"]
    if car.fuel_type == "diesel":
        return table["diesel"]
    cc = car.engine_cc or 0
    return table["petrol_lt_3l"] if cc < 3000 else table["petrol_ge_3l"]


def calc_turnkey(
    car: Car,
    age_years: int = 0,
    cny_rate: Optional[float] = None,
    delivery_cost: Optional[float] = None,
) -> CostBreakdown:
    """Полный расчёт стоимости автомобиля «под ключ».

    age_years: 0 — «до 3 лет», 3..5 — «3–5 лет» (условия пошлины различаются).
    """
    cny_rate = cny_rate if cny_rate is not None else config.CNY_RATE
    delivery = delivery_cost if delivery_cost is not None else config.DELIVERY_COST

    price_rub = car.price_cny * cny_rate
    duty, duty_note = _customs_duty(car, price_rub, age_years)
    accise = _accise(car)
    recycling = _recycling_fee(car, age_years)

    items = [
        (f"Автомобиль {car.name_cn}", price_rub,
         f"{format_cny(car.price_cny)} × {cny_rate:.2f} ₽"),
        ("Оформление и вывоз в Китае", config.CHINA_FIXED_EXPENSES, "фиксировано"),
        ("Доставка Китай → РФ", delivery, "автовоз / ж/д"),
        ("Таможенная пошлина", duty, duty_note),
        ("Акциз", accise, f"{car.power_hp or 0} л.с."),
        ("Утилизационный сбор", recycling, "физлицо, личное пользование"),
        ("СБКТС + ЭПТС + лаборатория", config.SBKTS_COST, "фиксировано"),
    ]
    total = sum(amount for _, amount, _ in items)

    breakdown = CostBreakdown(
        car=car,
        age_years=age_years,
        items=items,
        total=total,
        russia_price_rub=car.russia_price_rub,
    )
    if car.russia_price_rub:
        breakdown.savings = car.russia_price_rub - total
        if breakdown.savings < 0:
            breakdown.notes.append(
                "Ориентир цены в РФ ниже расчёта — проверьте курс и вводные данные."
            )
    breakdown.notes.append(
        "Ставки демонстрационные: актуализируйте их в config.py перед реальным расчётом."
    )
    return breakdown
