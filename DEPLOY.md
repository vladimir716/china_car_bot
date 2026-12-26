# Деплой бота на бесплатный хостинг

Бот поддерживает два режима (`BOT_MODE` в `.env`):

- `polling` — long polling, подходит для локального запуска, VDS и Koyeb;
- `webhook` — приём обновлений через HTTP, нужен на Render (бесплатный план
  «засыпает» без входящих запросов).

В обоих режимах на порту `$PORT` (по умолчанию 8080) работает мини-сервер
с `GET /` и `GET /healthz` — health-check хостинга проходит автоматически.

## Шаг 0. Токен бота

Создайте бота в [@BotFather](https://t.me/BotFather): команда `/newbot` →
имя → username. Полученный токен вида `123456:ABC-DEF...` понадобится ниже.
Никогда не коммитьте его: `.env` уже добавлен в `.gitignore`.

## Вариант 1. Render.com (рекомендую)

Бесплатный план без карты. Минус: сервис засыпает после ~15 минут простоя и
просыпается по входящему вебхуку — первое сообщение после паузы может идти
20–60 секунд.

1. Запушьте код в GitHub-репозиторий (приватный подойдёт):

   ```bash
   cd china_car_bot
   git init
   git add .
   git commit -m "china-car-bot"
   git branch -M main
   git remote add origin https://github.com/<ВАШ_ЛОГИН>/china_car_bot.git
   git push -u origin main
   ```

2. На [render.com](https://render.com) → **New + → Blueprint** → подключите
   GitHub → выберите репозиторий. Файл `render.yaml` уже описывает сервис:
   сборка `pip install -r requirements.txt`, старт `python main.py`,
   режим `webhook`, health-check `/healthz`.

   (Либо вручную: **New + → Web Service** → репозиторий → команды те же.)

   Если не хотите связывать GitHub с Render: создайте **публичный**
   репозиторий и на Render выберите **New + → Web Service → Public Git
   repository** → вставьте URL репозитория. Тогда задайте настройки вручную:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `python main.py`
   - Environment: `BOT_TOKEN`, `BOT_MODE=webhook`
   - Health Check Path: `/healthz`

3. В настройках сервиса → **Environment** задайте:
   - `BOT_TOKEN` — токен из шага 0.

   `WEBHOOK_URL` задавать не нужно: бот возьмёт его из `RENDER_EXTERNAL_URL`.

4. Нажмите **Deploy** и дождитесь статуса Live. В логах должно появиться
   `Webhook установлен: https://...onrender.com/webhook`.

## Вариант 2. Koyeb (без засыпания)

Бесплатный план: один веб-сервис (512 МБ), карта не нужна. Сервис не спит —
бот работает в режиме `polling` без каких-либо webhook.

1. Запушьте код в GitHub (как в шаге 1 выше).
2. На [koyeb.com](https://koyeb.com) → **Create Service → Web Service** →
   GitHub → выберите репозиторий. Сборщик оставьте авто (Buildpack):
   `requirements.txt` + `Procfile` определят команду `python main.py`.
3. Переменные окружения: `BOT_TOKEN=<токен>`. Режим по умолчанию —
   `polling`, ничего дополнительно не нужно.
4. Deploy → в логах должно появиться `Бот запущен (polling)`.

## Вариант 3. Локально на своём ПК (быстрее всего опробовать)

```bash
cd china_car_bot
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env          # вписать BOT_TOKEN
python main.py
```

Пока процесс запущен и ПК включён — бот отвечает.

## PythonAnywhere

Бесплатный план допускает запросы к `api.telegram.org`, но без
«always-on» задач, а веб-приложения там работают через WSGI, который
aiogram 3 напрямую не поддерживает — потребуется WSGI-прослойка.
Если нужен именно PythonAnywhere — скажите, я её добавлю.

## Переменные окружения

| Переменная     | Назначение                                                              |
|----------------|-------------------------------------------------------------------------|
| `BOT_TOKEN`    | токен от @BotFather (обязательна)                                       |
| `BOT_MODE`     | `webhook` на Render, `polling` на Koyeb/локально (по умолчанию polling) |
| `WEBHOOK_URL`  | публичный URL при webhook; на Render — автоматически                    |
| `WEBHOOK_PATH` | путь вебхука, по умолчанию `/webhook`                                   |
| `PORT`         | порт сервера; хостинги задают сами                                      |
