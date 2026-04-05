import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Bot
from database import db
from config import REMINDER_HOURS

logger = logging.getLogger(__name__)


class ReminderService:
    def __init__(self, bot: Bot):
        self.bot = bot
        self.running = False
        self.task = None
    
    async def start(self):
        """Start the reminder service"""
        self.running = True
        self.task = asyncio.create_task(self._reminder_loop())
    
    async def stop(self):
        """Stop the reminder service"""
        self.running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
    
    async def _reminder_loop(self):
        """Main loop that checks for pending reminders"""
        while self.running:
            try:
                await self._check_and_send_reminders()
                await asyncio.sleep(60)  # Check every minute
            except Exception:
                logger.exception("Error in reminder loop")
                await asyncio.sleep(60)
    
    async def _check_and_send_reminders(self):
        """Check for pending reminders and send them"""
        reminders = await db.get_pending_reminders()
        
        for reminder in reminders:
            try:
                check_in_time = reminder['check_in'].strftime("%H:%M")
                message = (
                    f"⏰ <b>Нагадування!</b>\n\n"
                    f"Ти зробила check-in о {check_in_time}.\n"
                    f"Минуло вже {REMINDER_HOURS} години.\n\n"
                    f"Не забудь зробити check-out! 🔴"
                )
                
                await self.bot.send_message(
                    chat_id=reminder['user_id'],
                    text=message,
                    parse_mode="HTML"
                )
                
                await db.mark_reminder_sent(reminder['id'])
            except Exception:
                logger.exception("Error sending reminder %s", reminder['id'])


async def schedule_reminder(user_id: int, session_id: int, check_in_time: datetime):
    """Schedule a reminder for a session"""
    reminder_time = check_in_time + timedelta(hours=REMINDER_HOURS)
    await db.add_reminder(user_id, session_id, reminder_time)
