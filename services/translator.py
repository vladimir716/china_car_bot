"""Перевод китайских названий и характеристик на русский язык.

Порядок работы:
1) встроенный словарь (мгновенно, работает офлайн);
2) если в тексте остались иероглифы — бесплатный Google-эндпоинт
   (client=gtx); при недоступности сети/API возвращается словарный вариант.

Для полностью офлайн-режима задайте TRANSLATOR_API=dict в .env.
"""
import asyncio
import re
from typing import Dict, List, Tuple

import requests

# Встроенный словарь: китайский фрагмент → перевод.
# Замены идут по убыванию длины ключа, чтобы «综合续航» победил «续航».
DICTIONARY: Dict[str, str] = {
    # марки
    "比亚迪": "BYD",
    "理想": "Li Auto",
    "极氪": "Zeekr",
    "蔚来": "NIO",
    "吉利": "Geely",
    "坦克": "Tank",
    "奇瑞": "Chery",
    "长安": "Changan",
    "小鹏": "XPeng",
    "长城": "GWM",
    "红旗": "Hongqi",
    "领克": "Lynk & Co",
    "星途": "Exeed",
    "欧拉": "Ora",
    "深蓝": "Deepal",
    # модели и серии
    "宋PLUS": "Song Plus",
    "宋Pro": "Song Pro",
    "汉": "Han",
    "唐": "Tang",
    "秦": "Qin",
    "海豹": "Seal",
    "海豚": "Dolphin",
    "星越L": "Xingyue L",
    "瑞虎8": "Tiggo 8",
    "瑞虎": "Tiggo",
    # слова в названиях
    "荣耀版": "Honor Edition",
    "冠军版": "Champion Edition",
    "尊贵型": "Premium",
    "旗舰型": "Flagship",
    # характеристики
    "发动机": "Двигатель",
    "综合功率": "Суммарная мощность",
    "综合续航": "Суммарный запас хода",
    "纯电续航": "Запас хода на электротяге",
    "续航": "Запас хода",
    "变速箱": "Коробка передач",
    "驱动": "Привод",
    "电池": "Батарея",
    "加速": "Разгон 0–100 км/ч",
    "油耗": "Расход топлива",
    "四驱": "полный привод",
    "前驱": "передний привод",
    "后驱": "задний привод",
    "双电机": "два электромотора",
    "千瓦时": "кВт·ч",
    "元": "юаней",
    "升": "л",
    "秒": "с",
}

_SORTED_KEYS = sorted(DICTIONARY, key=len, reverse=True)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"


class Translator:
    """Перевод zh → ru: словарь + опциональный бесплатный API."""

    def __init__(self, use_api: bool = True, timeout: float = 5.0) -> None:
        self._use_api = use_api
        self._timeout = timeout

    def translate_sync(self, text: str) -> str:
        if not text:
            return text
        result = text
        for key in _SORTED_KEYS:
            result = result.replace(key, DICTIONARY[key])
        if self._use_api and _CJK_RE.search(result):
            result = self._google_translate(result)
        return result

    async def translate(self, text: str) -> str:
        return await asyncio.to_thread(self.translate_sync, text)

    async def translate_specs(self, specs: Dict[str, str]) -> List[Tuple[str, str]]:
        """Перевести словарь характеристик в список пар (ключ, значение)."""
        return [(await self.translate(key), await self.translate(value))
                for key, value in specs.items()]

    def _google_translate(self, text: str) -> str:
        try:
            resp = requests.get(
                _GOOGLE_URL,
                params={"client": "gtx", "sl": "zh-CN", "tl": "ru",
                        "dt": "t", "q": text},
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            segments = data[0] if isinstance(data, list) and data else []
            translated = "".join(seg[0] for seg in segments if seg and seg[0])
            return translated or text
        except Exception:  # сеть, лимиты, блокировка — отдаём словарный вариант
            return text
