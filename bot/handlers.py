"""Команды, FSM-сценарии, карточки автомобилей и приём заявок.

Сценарии:
- каталог с пагинацией (inline-кнопки) и карточки авто;
- расчёт «под ключ»: из карточки или через FSM (/calc);
- заявка через FSM: имя → телефон → подтверждение, сохранение в JSON.
"""
import asyncio
import json
import logging
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

import config
from parsers import create_parser
from parsers.base import Car, CarParser
from services.calculator import calc_turnkey, format_cny, format_money
from services.translator import Translator

logger = logging.getLogger(__name__)

router = Router()
parser: CarParser = create_parser()
translator = Translator(use_api=config.TRANSLATOR_USE_API)

PAGE_SIZE = 5
PHONE_RE = re.compile(r"^\+?[\d][\d\s\-()]{6,19}$")


# ---------------------------------------------------------------------------
# FSM-состояния
# ---------------------------------------------------------------------------
class CalcStates(StatesGroup):
    choosing_car = State()
    choosing_age = State()


class OrderStates(StatesGroup):
    name = State()
    phone = State()
    confirm = State()


# ---------------------------------------------------------------------------
# Callback-данные inline-кнопок
# ---------------------------------------------------------------------------
class CatalogPageCb(CallbackData, prefix="cat"):
    page: int
    calc: bool = False  # True — выбор авто внутри сценария /calc


class CarCb(CallbackData, prefix="car"):
    car_id: str
    back_page: int = 0


class CalcSelectCb(CallbackData, prefix="calcsel"):
    car_id: str


class CalcCb(CallbackData, prefix="calc"):
    car_id: str
    age: int


class AgeCb(CallbackData, prefix="age"):
    car_id: str
    age: int


class OrderCb(CallbackData, prefix="order"):
    car_id: str


class ConfirmCb(CallbackData, prefix="confirm"):
    action: str  # yes | no


# ---------------------------------------------------------------------------
# Клавиатуры и представления
# ---------------------------------------------------------------------------
def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🚗 Каталог"), KeyboardButton(text="💰 Рассчитать")],
            [KeyboardButton(text="📝 Заявка"), KeyboardButton(text="📊 Курс и ставки")],
            [KeyboardButton(text="❓ Помощь")],
        ],
        resize_keyboard=True,
    )


def age_keyboard(car_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🕐 До 3 лет",
                    callback_data=AgeCb(car_id=car_id, age=0).pack(),
                ),
                InlineKeyboardButton(
                    text="🕓 3–5 лет",
                    callback_data=AgeCb(car_id=car_id, age=4).pack(),
                ),
            ]
        ]
    )


async def catalog_view(page: int, for_calc: bool = False) -> Tuple[str, InlineKeyboardMarkup]:
    """Текст и клавиатура страницы каталога."""
    cars = await parser.get_cars()
    if not cars:
        return "Каталог пуст 🤷", InlineKeyboardMarkup(inline_keyboard=[])

    pages = max(1, math.ceil(len(cars) / PAGE_SIZE))
    page = page % pages
    builder = InlineKeyboardBuilder()
    for car in cars[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]:
        data = (
            CalcSelectCb(car_id=car.id).pack()
            if for_calc
            else CarCb(car_id=car.id, back_page=page).pack()
        )
        builder.button(
            text=f"{car.brand_cn} {car.model_cn} · {format_cny(car.price_cny)}",
            callback_data=data,
        )
    builder.adjust(1)
    if pages > 1:
        row = []
        if page > 0:
            row.append(InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=CatalogPageCb(page=page - 1, calc=for_calc).pack(),
            ))
        if page < pages - 1:
            row.append(InlineKeyboardButton(
                text="Вперёд ➡️",
                callback_data=CatalogPageCb(page=page + 1, calc=for_calc).pack(),
            ))
        if row:
            builder.row(*row)

    header = (
        "Выберите автомобиль для расчёта:"
        if for_calc
        else "🚗 <b>Каталог (демо-данные)</b>\n\nВыберите автомобиль:"
    )
    return f"{header}\n\nСтраница {page + 1} из {pages}", builder.as_markup()


async def _edit_or_send(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    """Отредактировать сообщение, при неудаче — отправить новым."""
    if cb.message is None:
        return
    try:
        await cb.message.edit_text(text, reply_markup=markup)
    except Exception as exc:  # фото-подпись, устаревшее сообщение и т. п.
        logger.debug("Не удалось отредактировать сообщение: %s", exc)
        await cb.message.answer(text, reply_markup=markup)


async def send_car_card(chat: Optional[Message], car: Car, back_page: int = 0) -> None:
    """Карточка автомобиля: фото, перевод характеристик, кнопки действий."""
    if chat is None:
        return
    name = await translator.translate(car.name_cn)
    lines = [
        f"🚙 <b>{name}</b>",
        "",
        f"🇨🇳 Цена в Китае: <b>{format_cny(car.price_cny)}</b> "
        f"≈ {format_money(car.price_cny * config.CNY_RATE)}",
    ]
    if car.russia_price_rub:
        lines.append(f"🇷🇺 Ориентир цены в РФ: {format_money(car.russia_price_rub)}")
    lines.append("")
    lines.append("<b>Характеристики</b>")
    for key, value in await translator.translate_specs(car.specs):
        lines.append(f"• <b>{key}</b>: {value}")
    lines.append("")
    lines.append("Что дальше? Выберите действие 👇")
    caption = "\n".join(lines)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text="💰 Расчёт «под ключ» (до 3 лет)",
                callback_data=CalcCb(car_id=car.id, age=0).pack(),
            )],
            [InlineKeyboardButton(
                text="💰 Расчёт (3–5 лет)",
                callback_data=CalcCb(car_id=car.id, age=4).pack(),
            )],
            [InlineKeyboardButton(
                text="📝 Оставить заявку",
                callback_data=OrderCb(car_id=car.id).pack(),
            )],
            [InlineKeyboardButton(
                text="⬅️ К каталогу",
                callback_data=CatalogPageCb(page=back_page).pack(),
            )],
        ]
    )
    if car.image_url:
        try:
            await chat.answer_photo(car.image_url, caption=caption, reply_markup=kb)
            return
        except Exception as exc:
            logger.warning("Не удалось загрузить фото: %s", exc)
    await chat.answer(caption, reply_markup=kb)


async def send_breakdown(chat: Optional[Message], car: Car, age_years: int) -> None:
    """Карточка расчёта «под ключ»."""
    if chat is None:
        return
    name = await translator.translate(car.name_cn)
    bd = calc_turnkey(car, age_years=age_years)
    age_label = "до 3 лет" if age_years <= 3 else "3–5 лет"
    lines = [
        "🧮 <b>Расчёт «под ключ»</b>",
        f"🚙 {name} · возраст {age_label}",
        "",
    ]
    for label, amount, note in bd.items:
        if label.startswith("Автомобиль "):
            label = f"Автомобиль {name}"
        lines.append(f"• {label}: <b>{format_money(amount)}</b> <i>({note})</i>")
    lines.append("")
    lines.append(f"🏁 <b>Итого «под ключ»: {format_money(bd.total)}</b>")
    if bd.savings is not None:
        if bd.savings >= 0:
            lines.append(
                f"💡 Ориентировочная выгода против покупки в РФ: "
                f"<b>+{format_money(bd.savings)}</b>"
            )
        else:
            lines.append(
                f"⚠️ Дороже ориентира цены в РФ на <b>{format_money(-bd.savings)}</b>"
            )
    for note in bd.notes:
        lines.append(f"⚠️ {note}")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text="📝 Оставить заявку",
                callback_data=OrderCb(car_id=car.id).pack(),
            )]
        ]
    )
    await chat.answer("\n".join(lines), reply_markup=kb)


# ---------------------------------------------------------------------------
# Команды и главное меню
# ---------------------------------------------------------------------------
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        "👋 Здравствуйте!\n\n"
        "Я помогу подобрать автомобиль из Китая и посчитать его стоимость "
        "<b>«под ключ»</b>: таможенная пошлина, акциз, утильсбор, доставка — "
        "всё в одном расчёте.\n\n"
        "Работаю в демо-режиме: каталог и ставки — примерные.\n"
        "Выберите действие в меню 👇"
    )
    await message.answer(text, reply_markup=main_menu_kb())


@router.message(Command("help"))
@router.message(F.text == "❓ Помощь")
async def cmd_help(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        "❓ <b>Как пользоваться ботом</b>\n\n"
        "🚗 <b>Каталог</b> — список автомобилей и их карточки.\n"
        "💰 <b>Рассчитать</b> — расчёт «под ключ» для выбранной машины.\n"
        "📝 <b>Заявка</b> — оставить заявку, менеджер свяжется с вами.\n"
        "📊 <b>Курс и ставки</b> — параметры текущего расчёта.\n\n"
        "Команды: /start, /catalog, /calc, /order, /rates, /help, /cancel"
    )
    await message.answer(text, reply_markup=main_menu_kb())


@router.message(Command("catalog"))
@router.message(F.text == "🚗 Каталог")
async def cmd_catalog(message: Message, state: FSMContext) -> None:
    await state.clear()
    text, markup = await catalog_view(0)
    await message.answer(text, reply_markup=markup)


@router.message(Command("rates"))
@router.message(F.text == "📊 Курс и ставки")
async def cmd_rates(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        "📊 <b>Параметры расчёта</b>\n\n"
        f"💱 Курс: 1 ¥ = <b>{config.CNY_RATE:.2f} ₽</b>\n"
        f"💶 Курс: 1 € = <b>{config.EUR_RATE:.2f} ₽</b>\n\n"
        f"🚚 Доставка Китай → РФ: {format_money(config.DELIVERY_COST)}\n"
        f"📄 Оформление в Китае: {format_money(config.CHINA_FIXED_EXPENSES)}\n"
        f"🔖 СБКТС + ЭПТС + лаборатория: {format_money(config.SBKTS_COST)}\n\n"
        "🛃 <b>Пошлина (до 3 лет)</b>\n"
        f"• ДВС / гибрид: {config.DUTY_RATE_ICE * 100:.0f}% стоимости\n"
        f"• Электромобиль: {config.DUTY_RATE_EV * 100:.0f}% стоимости\n"
        f"• Минимум для ДВС: {config.DUTY_MIN_EUR_PER_CC['petrol']:g} €/см³\n\n"
        "♻️ <b>Утильсбор (физлицо, до 3 лет)</b>\n"
        f"• ДВС до 3 л / гибрид / ЭМ: {format_money(config.RECYCLING_FEE['petrol_lt_3l'])}\n"
        f"• ДВС от 3 л / дизель: {format_money(config.RECYCLING_FEE['petrol_ge_3l'])}\n\n"
        f"⛽ <b>Акциз</b>: от {config.ACCISE_RATES[1][1]} ₽/л.с. (мощность от 90 л.с.)\n\n"
        "⚠️ Ставки демонстрационные: обновите их в config.py."
    )
    await message.answer(text)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Действие отменено. Продолжим?", reply_markup=main_menu_kb())


# ---------------------------------------------------------------------------
# Каталог: пагинация и карточки
# ---------------------------------------------------------------------------
@router.callback_query(CatalogPageCb.filter())
async def catalog_page(cb: CallbackQuery, callback_data: CatalogPageCb) -> None:
    text, markup = await catalog_view(callback_data.page, for_calc=callback_data.calc)
    await _edit_or_send(cb, text, markup)
    await cb.answer()


@router.callback_query(CarCb.filter())
async def car_card(cb: CallbackQuery, callback_data: CarCb) -> None:
    car = await parser.get_car(callback_data.car_id)
    await cb.answer()
    if car is None:
        if cb.message:
            await cb.message.answer("Автомобиль не найден 🤷")
        return
    await send_car_card(cb.message, car, callback_data.back_page)


# ---------------------------------------------------------------------------
# Расчёт «под ключ»
# ---------------------------------------------------------------------------
@router.callback_query(CalcCb.filter())
async def calc_from_card(cb: CallbackQuery, callback_data: CalcCb) -> None:
    await cb.answer()
    car = await parser.get_car(callback_data.car_id)
    if car is None:
        if cb.message:
            await cb.message.answer("Автомобиль не найден 🤷")
        return
    await send_breakdown(cb.message, car, callback_data.age)


@router.message(Command("calc"))
@router.message(F.text == "💰 Рассчитать")
async def cmd_calc(message: Message, state: FSMContext) -> None:
    await state.set_state(CalcStates.choosing_car)
    text, markup = await catalog_view(0, for_calc=True)
    await message.answer(text, reply_markup=markup)


@router.callback_query(CalcStates.choosing_car, CalcSelectCb.filter())
async def calc_choose_car(cb: CallbackQuery, callback_data: CalcSelectCb,
                          state: FSMContext) -> None:
    await state.update_data(car_id=callback_data.car_id)
    await state.set_state(CalcStates.choosing_age)
    if cb.message:
        await cb.message.edit_text(
            "Сколько лет автомобилю на момент ввоза?",
            reply_markup=age_keyboard(callback_data.car_id),
        )
    await cb.answer()


@router.callback_query(CalcStates.choosing_age, AgeCb.filter())
async def calc_choose_age(cb: CallbackQuery, callback_data: AgeCb,
                          state: FSMContext) -> None:
    await state.clear()
    await cb.answer()
    car = await parser.get_car(callback_data.car_id)
    if car is None:
        if cb.message:
            await cb.message.answer("Автомобиль не найден 🤷")
        return
    await send_breakdown(cb.message, car, callback_data.age)


# ---------------------------------------------------------------------------
# Заявки
# ---------------------------------------------------------------------------
@router.message(Command("order"))
@router.message(F.text == "📝 Заявка")
async def cmd_order(message: Message, state: FSMContext) -> None:
    await state.set_state(OrderStates.name)
    await state.update_data(car_id=None)
    await message.answer("📝 Оформляем заявку.\nКак вас зовут? (имя и фамилия)")


@router.callback_query(OrderCb.filter())
async def order_from_card(cb: CallbackQuery, callback_data: OrderCb,
                          state: FSMContext) -> None:
    await cb.answer()
    await state.set_state(OrderStates.name)
    await state.update_data(car_id=callback_data.car_id)
    if cb.message:
        await cb.message.answer(
            "📝 Оформляем заявку на выбранный автомобиль.\n"
            "Как вас зовут? (имя и фамилия)"
        )


@router.message(OrderStates.name)
async def order_name(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if text in MENU_ACTIONS:  # переключение на меню из сценария
        await state.clear()
        await MENU_ACTIONS[text](message, state)
        return
    if len(text) < 2:
        await message.answer("Имя слишком короткое. Введите ещё раз:")
        return
    await state.update_data(name=text)
    await state.set_state(OrderStates.phone)
    await message.answer("Отлично! Теперь номер телефона.\nНапример: +7 900 123-45-67")


@router.message(OrderStates.phone)
async def order_phone(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if text in MENU_ACTIONS:
        await state.clear()
        await MENU_ACTIONS[text](message, state)
        return
    if not PHONE_RE.match(text):
        await message.answer("Похоже, это не номер телефона. Введите ещё раз:")
        return
    await state.update_data(phone=text)
    await state.set_state(OrderStates.confirm)
    data = await state.get_data()
    car = await parser.get_car(data.get("car_id")) if data.get("car_id") else None
    car_name = await translator.translate(car.name_cn) if car else "не выбран"
    lines = [
        "Проверьте данные заявки:",
        "",
        f"👤 Имя: {data.get('name')}",
        f"📞 Телефон: {text}",
        f"🚙 Автомобиль: {car_name}",
        "",
        "Всё верно?",
    ]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Подтвердить",
                    callback_data=ConfirmCb(action="yes").pack(),
                ),
                InlineKeyboardButton(
                    text="❌ Отмена",
                    callback_data=ConfirmCb(action="no").pack(),
                ),
            ]
        ]
    )
    await message.answer("\n".join(lines), reply_markup=kb)


@router.callback_query(OrderStates.confirm, ConfirmCb.filter())
async def order_confirm(cb: CallbackQuery, callback_data: ConfirmCb,
                        state: FSMContext) -> None:
    if callback_data.action == "no":
        await state.clear()
        if cb.message:
            await cb.message.edit_text("❌ Заявка отменена.")
        await cb.answer()
        return
    data = await state.get_data()
    await state.clear()
    car = await parser.get_car(data.get("car_id")) if data.get("car_id") else None
    order = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "user_id": cb.from_user.id,
        "username": cb.from_user.username,
        "name": data.get("name"),
        "phone": data.get("phone"),
        "car_id": data.get("car_id"),
        "car_name_cn": car.name_cn if car else None,
    }
    await save_order(order)
    if cb.message:
        await cb.message.edit_text(
            "✅ Заявка принята!\n\nМенеджер свяжется с вами в ближайшее время."
        )
    await cb.answer()


def _save_order_sync(order: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    orders: List[dict] = []
    if path.exists():
        try:
            orders = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            orders = []
    orders.append(order)
    path.write_text(json.dumps(orders, ensure_ascii=False, indent=2), encoding="utf-8")


async def save_order(order: dict) -> None:
    await asyncio.to_thread(_save_order_sync, order, Path(config.ORDERS_FILE))


# ---------------------------------------------------------------------------
# Прочие сообщения
# ---------------------------------------------------------------------------
@router.message()
async def unknown(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if text in MENU_ACTIONS:
        await state.clear()
        await MENU_ACTIONS[text](message, state)
        return
    await message.answer(
        "Я вас не понял 🤔\nИспользуйте меню или команду /help.",
        reply_markup=main_menu_kb(),
    )


MENU_ACTIONS: Dict[str, Callable] = {
    "🚗 Каталог": cmd_catalog,
    "💰 Рассчитать": cmd_calc,
    "📝 Заявка": cmd_order,
    "📊 Курс и ставки": cmd_rates,
    "❓ Помощь": cmd_help,
}
