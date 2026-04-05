#!/usr/bin/env bash

set -uo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

PASS_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR" || exit 1

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  echo -e "${GREEN}PASS${NC}  $1"
}

warn() {
  WARN_COUNT=$((WARN_COUNT + 1))
  echo -e "${YELLOW}WARN${NC}  $1"
}

fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  echo -e "${RED}FAIL${NC}  $1"
}

env_value() {
  local key="$1"
  local value
  value=$(grep -E "^${key}=" .env 2>/dev/null | tail -n 1 | cut -d'=' -f2-)
  echo "$value"
}

validate_csv_ids() {
  local raw="$1"
  local label="$2"
  local item
  IFS=',' read -ra parts <<< "$raw"
  for item in "${parts[@]}"; do
    item="$(echo "$item" | xargs)"
    if [ -z "$item" ]; then
      continue
    fi
    if [[ ! "$item" =~ ^[0-9]+$ ]]; then
      fail "$label contains non-numeric value: '$item'"
      return 1
    fi
  done
  pass "$label format is valid"
  return 0
}

echo -e "${GREEN}=== Service Readiness Validator ===${NC}"
echo "Project: $ROOT_DIR"
echo

# Basic file checks
[ -f "scheduler-bot.service" ] && pass "scheduler-bot.service exists" || fail "scheduler-bot.service is missing"
[ -f "bot.py" ] && pass "bot.py exists" || fail "bot.py is missing"
[ -f "requirements.txt" ] && pass "requirements.txt exists" || fail "requirements.txt is missing"

# Environment checks
if [ ! -f ".env" ]; then
  fail ".env is missing (copy from .env.example)"
else
  pass ".env exists"

  BOT_TOKEN="$(env_value BOT_TOKEN)"
  ACCESS_MODE="$(env_value ACCESS_MODE)"
  ALLOWED_USER_IDS="$(env_value ALLOWED_USER_IDS)"
  ALLOWED_USER_ID="$(env_value ALLOWED_USER_ID)"

  if [ -z "$BOT_TOKEN" ]; then
    fail "BOT_TOKEN is empty"
  elif [[ "$BOT_TOKEN" == *"your_bot_token"* ]] || [[ "$BOT_TOKEN" == *"ВАШ_ТОКЕН"* ]]; then
    fail "BOT_TOKEN looks like a placeholder"
  else
    pass "BOT_TOKEN is set"
  fi

  if [ -z "$ACCESS_MODE" ]; then
    warn "ACCESS_MODE is not set; config.py will default to 'restricted'"
    ACCESS_MODE="restricted"
  fi

  if [ "$ACCESS_MODE" = "restricted" ] || [ "$ACCESS_MODE" = "public" ]; then
    pass "ACCESS_MODE is valid ($ACCESS_MODE)"
  else
    fail "ACCESS_MODE must be 'restricted' or 'public'"
  fi

  if [ "$ACCESS_MODE" = "restricted" ]; then
    if [ -z "$ALLOWED_USER_IDS" ] && [ -z "$ALLOWED_USER_ID" ]; then
      fail "restricted mode requires ALLOWED_USER_IDS or ALLOWED_USER_ID"
    else
      [ -n "$ALLOWED_USER_IDS" ] && validate_csv_ids "$ALLOWED_USER_IDS" "ALLOWED_USER_IDS"
      if [ -n "$ALLOWED_USER_ID" ]; then
        if [[ "$ALLOWED_USER_ID" =~ ^[0-9]+$ ]]; then
          pass "ALLOWED_USER_ID format is valid"
        else
          fail "ALLOWED_USER_ID must be numeric"
        fi
      fi
    fi
  fi
fi

# Virtual environment and dependency checks
VENV_PYTHON="$ROOT_DIR/venv/bin/python"
if [ -x "$VENV_PYTHON" ]; then
  pass "venv python exists: $VENV_PYTHON"
  if "$VENV_PYTHON" - <<'PY'
import importlib.util
mods = ["aiogram", "aiosqlite", "dotenv", "reportlab", "pytz"]
missing = [m for m in mods if importlib.util.find_spec(m) is None]
if missing:
    print("MISSING:" + ",".join(missing))
    raise SystemExit(1)
print("OK")
PY
  then
    pass "required Python packages are available in venv"
  else
    fail "missing packages in venv (run: source venv/bin/activate && pip install -r requirements.txt)"
  fi
else
  fail "venv python is missing ($VENV_PYTHON)"
fi

# Service unit sanity checks
if [ -f "scheduler-bot.service" ]; then
  WORKDIR_LINE="$(grep -E '^WorkingDirectory=' scheduler-bot.service | cut -d'=' -f2-)"
  EXECSTART_LINE="$(grep -E '^ExecStart=' scheduler-bot.service | cut -d'=' -f2-)"
  USER_LINE="$(grep -E '^User=' scheduler-bot.service | cut -d'=' -f2-)"

  if [ -z "$WORKDIR_LINE" ]; then
    fail "WorkingDirectory is missing in scheduler-bot.service"
  elif [ "$WORKDIR_LINE" = "$ROOT_DIR" ]; then
    pass "WorkingDirectory matches project path"
  else
    warn "WorkingDirectory differs from current project path ($WORKDIR_LINE)"
  fi

  if [ -z "$EXECSTART_LINE" ]; then
    fail "ExecStart is missing in scheduler-bot.service"
  elif [[ "$EXECSTART_LINE" == *"venv/bin/python"* ]] && [[ "$EXECSTART_LINE" == *"bot.py"* ]]; then
    pass "ExecStart looks correct"
  else
    fail "ExecStart should point to venv python and bot.py"
  fi

  if [ -n "$USER_LINE" ]; then
    pass "Service User is set ($USER_LINE)"
  else
    fail "User is missing in scheduler-bot.service"
  fi

  if command -v systemd-analyze >/dev/null 2>&1; then
    if systemd-analyze verify scheduler-bot.service >/dev/null 2>&1; then
      pass "systemd-analyze verify passed"
    else
      warn "systemd-analyze verify reported issues"
    fi
  else
    warn "systemd-analyze is not available; skipping unit verification"
  fi
fi

echo
printf "Summary: %d passed, %d warnings, %d failed\n" "$PASS_COUNT" "$WARN_COUNT" "$FAIL_COUNT"

if [ "$FAIL_COUNT" -gt 0 ]; then
  echo -e "${RED}Service readiness check failed.${NC}"
  exit 1
fi

echo -e "${GREEN}Service readiness check passed.${NC}"
echo "You can use: sudo systemctl restart scheduler-bot"
