# LUMIÈRE — Telegram Beauty Demo

Русскоязычный демонстрационный бот салона красоты. Услуги, мастера, расписание, запись, отмена и перенос. Все услуги и цены вымышлены, запись учебная.

## Локальный запуск (Python 3.11+)

```bash
git clone https://github.com/Eduyard13/Telegram-bot.git
cd Telegram-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

В локальном файле .env заполните BOT_TOKEN токеном BotFather. Не коммитьте этот файл.

```bash
python bot.py
```

Откройте своего бота в Telegram и нажмите Start. Остановить процесс можно Ctrl+C.

ADMIN_CHAT_ID — необязательный ID чата администратора, который уже начал диалог с ботом. DATABASE_PATH — путь SQLite; для постоянного хостинга используйте сохраняемый диск. SALON_TIMEZONE — часовой пояс салона.

## Демонстрация

Выберите услугу, мастера, дату и время; подтвердите запись. Откройте «Мои записи», перенесите или отмените визит. Проверьте конфликт времени с другого аккаунта. Каталог редактируется в catalog.py.

## Ограничения

Не подключена реальная CRM, фотографии, персональные контакты и платежи. График условный (10–20 ежедневно); бот использует Telegram ID, не собирает телефон. FSM хранится в памяти, завершенные записи — SQLite. Для непрерывной работы нужен отдельный хостинг с одним процессом polling и постоянным диском. GitHub Pages не запускает Python. Перед коммерческим использованием необходимы тестирование и настройка реальных данных, правил обработки персональных данных и доступа администратора.

## LUMIÈRE Mini App

Мобильный интерфейс React/TypeScript обслуживает FastAPI. Mini App и бот используют одну SQLite, включая ранее созданные записи. Telegram подтверждает личность подписанными данными запуска. Портфолио содержит демонстрационные изображения, запись учебная.

### Браузерная демонстрация

Требуются Python 3.11+ и Node.js 22.12+ либо 24. Команды выполняются из корня репозитория.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
APP_MODE=development APP_DEMO=1 BOT_TOKEN= APP_URL= \
  .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 3011
```

Демо доступно локально по адресу `http://127.0.0.1:3011`. По умолчанию оно пишет в `data/demo.sqlite3`, а `DEMO_DATABASE_PATH` задаёт отдельный путь. Для административного интерфейса в этой демонстрации установите `DEMO_ADMIN=1`. Демо требует режима разработки и отдельной базы. Используйте его локально. Для разработки с Vite запустите API на порту 8011, затем `npm --prefix frontend run dev`.

### Проверки

```bash
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -v
npm --prefix frontend run build
```

Для Playwright запустите демонстрацию на порту 3011 с `DEMO_ADMIN=1` и новой SQLite через `DEMO_DATABASE_PATH`. Установите Chromium командой `cd frontend && npx playwright install chromium` или передайте путь к установленному браузеру через `CHROMIUM_PATH`. Затем выполните `npm --prefix frontend test`. PNG сохраняются в `frontend/test-results/screens` либо в каталоге `LUMIERE_SCREENSHOTS`. Четыре визуальные проверки воспроизводят согласованные состояния через тестовые ответы API, остальные сценарии обращаются к локальному серверу и SQLite.

Для запуска через существующего бота см. [DEPLOYMENT.md](DEPLOYMENT.md).
