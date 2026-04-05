# Work Hours Tracker Bot

A Telegram bot for tracking work sessions, weekly totals, time off, and PDF reports.
Built with `aiogram 3.x` and `SQLite`.

## Features

- Check-in and check-out flow with active-session protection
- Weekly totals and detailed weekly breakdown
- Time off support (vacation and sick leave)
- PDF reports (weekly and custom date ranges)
- Session editing (check-in/check-out updates and delete)
- Reminder notifications after configured hours
- Flexible access control:
  - `restricted` mode: only users from allowlist
  - `public` mode: all users can use the bot

## Requirements

- Python 3.10+
- Telegram bot token from [@BotFather](https://t.me/botfather)

## Installation

```bash
cd /home/ponchik/bots/scheduler_bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Configuration

Create `.env` from example:

```bash
cp .env.example .env
```

Set values in `.env`:

```env
BOT_TOKEN=your_bot_token_from_botfather
ACCESS_MODE=restricted
ALLOWED_USER_IDS=123456789,987654321
# ALLOWED_USER_ID=123456789  # legacy fallback (optional)
```

### Access Control

- `ACCESS_MODE=restricted`
  - Bot is available only to IDs from `ALLOWED_USER_IDS`
  - If `ALLOWED_USER_IDS` is empty, legacy `ALLOWED_USER_ID` is used as fallback
  - Startup fails fast if no allowed IDs are configured
- `ACCESS_MODE=public`
  - Bot is available to all Telegram users

To get your Telegram user ID, send any message to [@userinfobot](https://t.me/userinfobot).

## Run as a Service (systemd)

Example service file (`/etc/systemd/system/scheduler-bot.service`):

```ini
[Unit]
Description=Work Hours Scheduler Telegram Bot
After=network.target

[Service]
Type=simple
User=ponchik
WorkingDirectory=/home/ponchik/bots/scheduler_bot
Environment="PATH=/home/ponchik/bots/scheduler_bot/venv/bin"
ExecStart=/home/ponchik/bots/scheduler_bot/venv/bin/python bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable scheduler-bot
sudo systemctl start scheduler-bot
```

Check status and logs:

```bash
sudo systemctl status scheduler-bot
journalctl -u scheduler-bot -f
```

## Service Readiness Validator

Use `run.sh` to validate environment and systemd readiness before restarting service.

Important: this script does not run the bot in console mode.

```bash
./run.sh
```

It checks `.env`, access-mode config, `venv` packages, and `scheduler-bot.service` sanity.

## Bot Usage

Main commands and buttons:

- `/start`
- `🟢 Check-in`
- `🔴 Check-out`
- `📊 Weekly hours`
- `📋 Details`
- `📄 PDF report`
- `✏️ Edit sessions`
- `🏖 Vacation`
- `🤒 Sick leave`

## Project Structure

```text
scheduler_bot/
├── bot.py
├── config.py
├── database.py
├── handlers.py
├── keyboards.py
├── reminder.py
├── pdf_generator.py
├── run.sh
├── scheduler-bot.service
├── requirements.txt
├── .env.example
└── README.md
```

## Troubleshooting

- Bot does not respond:
  - Verify `BOT_TOKEN`
  - Check service status: `sudo systemctl status scheduler-bot`
  - Check logs: `journalctl -u scheduler-bot -f`
- Access denied in restricted mode:
  - Verify `ACCESS_MODE=restricted`
  - Verify numeric IDs in `ALLOWED_USER_IDS`
- PDF generation issues:
  - Ensure DejaVu fonts are installed

## Security Notes

- Do not commit `.env` to git
- Do not expose `BOT_TOKEN` publicly
- Prefer `restricted` mode for personal/private usage

## License

MIT
