"""HTTP-клиент для парсеров: сессия, заголовки браузера, ретраи, прокси.

Прокси задаётся через PROXY_URL в .env (например, http://user:pass@host:port)
— китайские площадки нередко блокируют зарубежные IP, и прокси это решает.
"""
import logging
import time
from typing import Dict, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

logger = logging.getLogger(__name__)

BROWSER_HEADERS: Dict[str, str] = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,ru;q=0.8,en;q=0.7",
    "Connection": "keep-alive",
}


class FetchError(Exception):
    """Источник недоступен/заблокирован."""


class HttpFetcher:
    """Сессия с браузерными заголовками, ретраями и опциональным прокси."""

    def __init__(self, proxy_url: Optional[str] = None,
                 timeout: Optional[float] = None, retries: int = 3) -> None:
        self.timeout = timeout if timeout is not None else config.HTTP_TIMEOUT
        self.session = requests.Session()
        self.session.headers.update(BROWSER_HEADERS)
        if proxy_url:
            self.session.proxies = {"http": proxy_url, "https": proxy_url}
        adapter = HTTPAdapter(
            max_retries=Retry(
                total=retries,
                connect=retries,
                read=retries,
                backoff_factor=1.5,
                status_forcelist=(500, 502, 503, 504),
                allowed_methods=frozenset({"GET"}),
            )
        )
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def get(self, url: str, params: Optional[dict] = None,
            headers: Optional[Dict[str, str]] = None,
            timeout: Optional[float] = None) -> str:
        """GET с ретраями; при неудаче — FetchError с понятным текстом."""
        last_error: Optional[BaseException] = None
        for attempt in range(2):
            try:
                resp = self.session.get(
                    url, params=params, headers=headers,
                    timeout=timeout or self.timeout,
                )
                resp.raise_for_status()
                return resp.text
            except Exception as exc:  # сеть, TLS, антибот-обрыв соединения
                last_error = exc
                logger.warning("fetch %s: %s (попытка %d)", url, exc, attempt + 1)
                time.sleep(2 * (attempt + 1))
        raise FetchError(f"Не удалось получить {url}: {type(last_error).__name__}: {last_error}")
