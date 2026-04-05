# Підсумок проєкту ✅

## Що реалізовано

- Telegram бот для обліку робочих годин (`aiogram 3.x` + `SQLite`).
- Check-in / Check-out, тижнева статистика, деталізація, PDF-звіти.
- Редагування сесій та облік `Vacation/Sick leave`.
- Нагадування після `REMINDER_HOURS`.
- Гнучкий контроль доступу:
  - `restricted` (allowlist через `ALLOWED_USER_IDS`)
  - `public` (доступ для всіх)

## Ключові файли

- `bot.py` - запуск бота
- `config.py` - конфігурація
- `database.py` - операції з БД
- `handlers.py` - обробники команд
- `reminder.py` - нагадування
- `scheduler-bot.service` - systemd unit

## Мінімальний запуск (service-only)

```bash
cd /home/ponchik/bots/scheduler_bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
```

Перед застосуванням `systemd`-команд запустіть validator:

```bash
./run.sh
```

`run.sh` перевіряє готовність до запуску сервісу і не запускає бота в консольному режимі.

Приклад `.env`:

```env
BOT_TOKEN=ВАШ_ТОКЕН
ACCESS_MODE=restricted
ALLOWED_USER_IDS=123456789
# ALLOWED_USER_ID=123456789  # legacy fallback (optional)
```

Запуск сервісу:

```bash
sudo cp scheduler-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable scheduler-bot
sudo systemctl start scheduler-bot
```

## Операційні команди

```bash
sudo systemctl status scheduler-bot
sudo journalctl -u scheduler-bot -f
sudo systemctl restart scheduler-bot
```

## Нотатки по доступу

- `restricted`: працює тільки для користувачів зі списку `ALLOWED_USER_IDS`.
- Якщо `ALLOWED_USER_IDS` порожній, використовується legacy `ALLOWED_USER_ID`.
- Якщо в `restricted` немає жодного дозволеного ID, бот завершує старт з помилкою (fail-fast).

## Де дивитися деталі

- `README.md` - повна англомовна документація
- `QUICKSTART.md` - короткий сценарій запуску
- `SETUP_INSTRUCTIONS.md` - детальна інструкція налаштування
