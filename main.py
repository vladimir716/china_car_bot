"""Точка входа: запуск бота.

Режимы работы (переменная BOT_MODE в .env):
- polling — long polling (локальный запуск, VDS, Koyeb);
- webhook — приём обновлений через HTTP (Render и подобные).

В любом режиме поднимается мини-сервер на порту $PORT (по умолчанию 8080)
с GET / и GET /healthz — для health-check хостинга.
"""
import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

import config
from bot.handlers import router


def _health_handler(_request: web.Request) -> web.Response:
    return web.json_response({"ok": True})


async def _start_health_server(port: int) -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", _health_handler)
    app.router.add_get("/healthz", _health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    return runner


async def _run_polling(bot: Bot, dp: Dispatcher) -> None:
    runner = await _start_health_server(config.WEBHOOK_PORT)
    logging.info("Health-сервер: http://0.0.0.0:%s/healthz", config.WEBHOOK_PORT)
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logging.info("Бот запущен (polling), опрашиваю Telegram...")
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()


async def _run_webhook(bot: Bot, dp: Dispatcher) -> None:
    koyeb_domain = os.getenv("KOYEB_PUBLIC_DOMAIN", "")
    base_url = (
        config.WEBHOOK_URL
        or os.getenv("RENDER_EXTERNAL_URL", "")
        or (f"https://{koyeb_domain}" if koyeb_domain else "")
    ).strip().rstrip("/")
    if not base_url:
        raise RuntimeError(
            "WEBHOOK_URL не задан: укажите публичный URL приложения "
            "в .env или в переменных окружения хостинга."
        )

    app = web.Application()
    app.router.add_get("/", _health_handler)
    app.router.add_get("/healthz", _health_handler)
    request_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=config.WEBHOOK_SECRET or None,
    )
    request_handler.register(app, path=config.WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    webhook_url = f"{base_url}{config.WEBHOOK_PATH}"
    await bot.set_webhook(
        webhook_url,
        secret_token=config.WEBHOOK_SECRET or None,
        drop_pending_updates=True,
    )
    logging.info("Webhook установлен: %s", webhook_url)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=config.WEBHOOK_PORT)
    await site.start()
    logging.info("Webhook-сервер слушает порт %s", config.WEBHOOK_PORT)
    await asyncio.Event().wait()


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN не задан. Скопируйте .env.example в .env "
            "и укажите токен бота от @BotFather."
        )

    bot = Bot(
        config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    if config.BOT_MODE == "webhook":
        await _run_webhook(bot, dp)
    else:
        await _run_polling(bot, dp)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Бот остановлен.")
