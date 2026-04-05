import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv('BOT_TOKEN')
DATABASE_PATH = 'work_hours.db'
TIMEZONE = 'Europe/Vienna'
REMINDER_HOURS = 4.5
TARGET_HOURS_PER_WEEK = 20
TRACKING_START_DATE = '2025-11-10'  # Monday, November 10, 2025

ACCESS_MODE = os.getenv('ACCESS_MODE', 'restricted').strip().lower()
if ACCESS_MODE not in {'restricted', 'public'}:
    raise ValueError(
        "Invalid ACCESS_MODE. Use 'restricted' or 'public'."
    )


def _parse_allowed_user_ids() -> set[int]:
    ids: set[int] = set()
    raw_csv = os.getenv('ALLOWED_USER_IDS', '').strip()
    if raw_csv:
        for item in raw_csv.split(','):
            cleaned = item.strip()
            if not cleaned:
                continue
            ids.add(int(cleaned))

    legacy_id = os.getenv('ALLOWED_USER_ID', '').strip()
    if legacy_id:
        ids.add(int(legacy_id))

    return ids


ALLOWED_USER_IDS = _parse_allowed_user_ids()

if ACCESS_MODE == 'restricted' and not ALLOWED_USER_IDS:
    raise ValueError(
        "Restricted mode requires at least one allowed user ID. "
        "Set ALLOWED_USER_IDS or ALLOWED_USER_ID."
    )
