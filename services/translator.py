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

# Латинские названия брендов → китайские (для поиска по китайским источникам)
BRAND_ALIASES = {
    "audi": "奥迪", "bmw": "宝马", "byd": "比亚迪", "mercedes": "奔驰",
    "benz": "奔驰", "honda": "本田", "toyota": "丰田", "volkswagen": "大众",
    "vw": "大众", "geely": "吉利", "chery": "奇瑞", "changan": "长安",
    "nio": "蔚来", "zeekr": "极氪", "xpeng": "小鹏", "li auto": "理想",
    "lixiang": "理想", "haval": "哈弗", "gwm": "长城", "tank": "坦克",
    "hongqi": "红旗", "exeed": "星途", "volvo": "沃尔沃", "mazda": "马自达",
    "nissan": "日产", "ford": "福特", "buick": "别克", "cadillac": "凯迪拉克",
    "lexus": "雷克萨斯", "porsche": "保时捷", "land rover": "路虎",
    "landrover": "路虎", "jaguar": "捷豹", "tesla": "特斯拉", "kia": "起亚",
    "hyundai": "现代", "subaru": "斯巴鲁", "skoda": "斯柯达", "peugeot": "标致",
    "citroen": "雪铁龙", "renault": "雷诺", "mitsubishi": "三菱",
    "magotan": "迈腾", "passat": "帕萨特", "camry": "凯美瑞", "accord": "雅阁",
    "a6l": "奥迪A6L", "a4l": "奥迪A4L", "song plus": "宋PLUS", "songplus": "宋PLUS",
    "tiggo": "瑞虎", "xingyue": "星越",
}

_SORTED_ALIASES = sorted(BRAND_ALIASES, key=len, reverse=True)


def normalize_search_query(text: str) -> str:
    """Заменить латинские названия брендов/моделей китайскими для поиска."""
    result = " " + text.lower() + " "
    for alias in _SORTED_ALIASES:
        if alias in result:
            result = result.replace(alias, BRAND_ALIASES[alias])
    return " ".join(result.split())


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
