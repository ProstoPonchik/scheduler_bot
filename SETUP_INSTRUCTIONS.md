# Інструкції з налаштування бота 🔧

## 1. Підготуйте Telegram-дані

1. Створіть бота через [@BotFather](https://t.me/botfather) (`/newbot`) і збережіть токен.
2. Отримайте Telegram User ID через [@userinfobot](https://t.me/userinfobot).

## 2. Налаштуйте середовище

```bash
cd /home/ponchik/bots/scheduler_bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
```

Рекомендований `.env`:

```env
BOT_TOKEN=ВАШ_ТОКЕН_ВІД_BOTFATHER
ACCESS_MODE=restricted
ALLOWED_USER_IDS=123456789,987654321
# ALLOWED_USER_ID=123456789  # legacy fallback (optional)
```

### Режими доступу

- `ACCESS_MODE=restricted`: доступ лише для ID зі списку `ALLOWED_USER_IDS`.
- `ACCESS_MODE=public`: доступ для всіх користувачів.

## 3. Запуск тільки як systemd service

Перед запуском сервісу запустіть validator:

```bash
./run.sh
```

`run.sh` перевіряє готовність середовища до `systemd` і не запускає `bot.py` у консолі.

```bash
sudo cp scheduler-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable scheduler-bot
sudo systemctl start scheduler-bot
```

Перевірка:

```bash
sudo systemctl status scheduler-bot
sudo journalctl -u scheduler-bot -f
```

## 4. Операційні команди

```bash
sudo systemctl restart scheduler-bot
sudo systemctl stop scheduler-bot
sudo systemctl start scheduler-bot
```

## 5. Перевірка після запуску

1. Відкрийте бота в Telegram.
2. Надішліть `/start`.
3. Перевірте `🟢 Check-in` та `🔴 Check-out`.
4. Перевірте `📊 Години за тиждень` і `📋 Деталі`.
5. Згенеруйте PDF-звіт.

## 6. Моніторинг і обслуговування

Логи сервісу:

```bash
sudo journalctl -u scheduler-bot -f
```

Останні записи:

```bash
sudo journalctl -u scheduler-bot -n 100 --no-pager
```

Резервна копія БД:

```bash
cp work_hours.db "work_hours.db.$(date +%Y%m%d_%H%M%S).backup"
```

## 7. Поширені проблеми

### Сервіс не стартує

```bash
sudo systemctl status scheduler-bot
sudo journalctl -u scheduler-bot -n 100 --no-pager
```

### Немає доступу до бота

1. Перевірте `ACCESS_MODE` у `.env`.
2. Для `restricted` перевірте правильність `ALLOWED_USER_IDS` (лише числа через кому).
3. Після змін перезапустіть сервіс:

```bash
sudo systemctl restart scheduler-bot
```

### PDF не генерується

```bash
sudo apt-get update
sudo apt-get install -y fonts-dejavu fonts-dejavu-core fonts-dejavu-extra
```
