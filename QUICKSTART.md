# Швидкий старт 🚀

## Крок 1: Створіть `.env`

```bash
cd /home/ponchik/bots/scheduler_bot
cp .env.example .env
nano .env
```

Приклад:

```env
BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
ACCESS_MODE=restricted
ALLOWED_USER_IDS=123456789
# ALLOWED_USER_ID=123456789  # legacy fallback (optional)
```

## Крок 2: Отримайте токен і User ID

1. Токен: створіть бота в [@BotFather](https://t.me/botfather) через `/newbot`.
2. User ID: напишіть [@userinfobot](https://t.me/userinfobot).

## Крок 3: Встановіть залежності

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Крок 4: Запустіть через systemd (service-only)

Перед запуском сервісу (рекомендовано) перевірте готовність:

```bash
./run.sh
```

Скрипт `run.sh` працює як validator і не запускає бота в консолі.

Після успішної перевірки:

```bash
sudo cp scheduler-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable scheduler-bot
sudo systemctl start scheduler-bot
```

## Крок 5: Перевірте стан і логи

```bash
sudo systemctl status scheduler-bot
sudo journalctl -u scheduler-bot -f
```

## Керування сервісом

```bash
sudo systemctl restart scheduler-bot
sudo systemctl stop scheduler-bot
sudo systemctl start scheduler-bot
```
