"""Офлайн-тесты парсеров на реальных образцах страниц (tests/samples)."""
import json
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from parsers.autohome_parser import (AutohomeParser, _extract_jsonp,
                                     parse_series_trims)
from parsers.che168_parser import Che168Parser
from parsers.pcauto_parser import PcautoParser
from services.translator import normalize_search_query
from bot.handlers import parse_query  # noqa: E402  (нужен aiogram, ставится отдельно)

SAMPLES = Path(__file__).parent / "samples"


class TestPcauto(unittest.TestCase):
    def setUp(self):
        self.parser = PcautoParser()
        self.html = (SAMPLES / "pcauto_series_sg2824.html").read_text(encoding="utf-8")

    def test_parse_series_page(self):
        cars = self.parser.parse_series_page(self.html, "2824")
        names = [c.name_cn for c in cars]
        self.assertIn("迈腾", names)
        self.assertTrue(any(c.price_cny == 174900 for c in cars), "цена серии 17.49万")
        self.assertTrue(any(c.name_cn == "帕萨特" and c.price_cny == 164500 for c in cars))
        self.assertGreaterEqual(len(cars), 5)
        self.assertTrue(all(c.source_name == "pcauto" for c in cars))


class TestAutohome(unittest.TestCase):
    def test_extract_jsonp(self):
        raw = (SAMPLES / "autohome_dealer18.json").read_text(encoding="utf-8")
        data = _extract_jsonp(raw)
        items = (data.get("body") or {}).get("item") or []
        self.assertGreaterEqual(len(items), 3)
        self.assertEqual(items[0]["SeriesId"], 18)
        self.assertGreater(items[0]["Price"], 0)

    def test_parse_series_trims(self):
        html = (SAMPLES / "autohome_series18.html").read_text(encoding="utf-8")
        series_name, trims = parse_series_trims(html)
        self.assertEqual(series_name, "奥迪A6L")
        self.assertGreaterEqual(len(trims), 5)
        ids = {sid for sid, _, _ in trims}
        self.assertIn(73298, ids)
        engine = next(e for sid, _, e in trims if sid == 73298)
        self.assertIn("马力", engine)

    def test_build_cars(self):
        raw = (SAMPLES / "autohome_dealer18.json").read_text(encoding="utf-8")
        items = (_extract_jsonp(raw).get("body") or {}).get("item") or []
        html = (SAMPLES / "autohome_series18.html").read_text(encoding="utf-8")
        _, trims = parse_series_trims(html)
        parser = AutohomeParser()
        cars = parser.build_cars(18, "奥迪A6L", items,
                                 {sid: (t, e) for sid, t, e in trims})
        self.assertGreaterEqual(len(cars), 3)
        self.assertEqual(cars[0].price_cny, 263300)
        self.assertIn("奥迪A6L", cars[0].name_cn)
        self.assertEqual(cars[0].source_name, "autohome")


class TestChe168(unittest.TestCase):
    def test_bootstrap_numbers(self):
        html = (SAMPLES / "che168_challenge.html").read_text(encoding="utf-8")
        obj = re.search(r"var e=\{(.*)\}", html, re.S).group(1)
        numbers = re.findall(r"[A-Za-z_$]+:(\d{6,})", obj)
        self.assertGreaterEqual(len(numbers), 3)
        status = "".join(numbers[0:3])
        self.assertTrue(status.isdigit() and len(status) > 15)
        ssid = re.search(r"\]\(t,(\d+)\)", html).group(1)
        self.assertTrue(ssid.isdigit())


class TestQueryParsing(unittest.TestCase):
    def test_full_query(self):
        f = parse_query("Audi A6L 2020-2023 до 50000 км до 300000 юаней")
        self.assertEqual(f.brand, "奥迪")
        self.assertIn("A6L", f.model or "")
        self.assertEqual((f.year_from, f.year_to), (2020, 2023))
        self.assertEqual(f.mileage_max_km, 50000)
        self.assertEqual(f.price_max_cny, 300000)

    def test_cn_brand_only(self):
        f = parse_query("比亚迪")
        self.assertEqual(f.brand, "比亚迪")

    def test_aliases(self):
        self.assertEqual(normalize_search_query("VW Passat"), "大众 帕萨特")


if __name__ == "__main__":
    unittest.main(verbosity=2)
