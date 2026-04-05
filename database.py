import aiosqlite
from datetime import datetime, timedelta, date
from typing import List, Tuple, Optional, Union
import pytz
from config import DATABASE_PATH, TIMEZONE


class Database:
    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = db_path
        self.tz = pytz.timezone(TIMEZONE)

    def _to_local_tz(self, dt: datetime) -> datetime:
        """Convert naive/aware datetime to configured local timezone."""
        if dt.tzinfo is None:
            return self.tz.localize(dt)
        return dt.astimezone(self.tz)
    
    async def init_db(self):
        """Initialize database and create tables if they don't exist"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS work_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    check_in TIMESTAMP NOT NULL,
                    check_out TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            await db.execute("""
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    session_id INTEGER NOT NULL,
                    reminder_time TIMESTAMP NOT NULL,
                    sent BOOLEAN DEFAULT 0,
                    FOREIGN KEY (session_id) REFERENCES work_sessions(id)
                )
            """)
            
            await db.execute("""
                CREATE TABLE IF NOT EXISTS time_off (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    date DATE NOT NULL,
                    type TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            await db.commit()
    
    async def check_in(self, user_id: int) -> Tuple[int, datetime]:
        """Create a new check-in record"""
        now = datetime.now(self.tz)
        # Round to minutes (discard seconds and microseconds)
        now = now.replace(second=0, microsecond=0)
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "INSERT INTO work_sessions (user_id, check_in) VALUES (?, ?)",
                (user_id, now)
            )
            session_id = cursor.lastrowid
            await db.commit()
            
            return session_id, now
    
    async def check_out(self, user_id: int) -> Optional[Tuple[datetime, datetime, float]]:
        """Complete the latest open session with check-out"""
        now = datetime.now(self.tz)
        # Round to minutes (discard seconds and microseconds)
        now = now.replace(second=0, microsecond=0)
        
        async with aiosqlite.connect(self.db_path) as db:
            # Find the latest open session (no check_out)
            cursor = await db.execute(
                "SELECT id, check_in FROM work_sessions WHERE user_id = ? AND check_out IS NULL ORDER BY check_in DESC LIMIT 1",
                (user_id,)
            )
            row = await cursor.fetchone()
            
            if not row:
                return None
            
            session_id, check_in_str = row
            check_in = self._to_local_tz(datetime.fromisoformat(check_in_str))
            
            # Update with check_out time
            await db.execute(
                "UPDATE work_sessions SET check_out = ?, updated_at = ? WHERE id = ?",
                (now, now, session_id)
            )
            await db.commit()
            
            # Calculate hours worked
            duration = (now - check_in).total_seconds() / 3600
            
            return check_in, now, duration
    
    async def has_active_session(self, user_id: int) -> bool:
        """Check if user has an active (unclosed) session"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT id FROM work_sessions WHERE user_id = ? AND check_out IS NULL LIMIT 1",
                (user_id,)
            )
            row = await cursor.fetchone()
            return row is not None
    
    async def get_active_session(self, user_id: int) -> Optional[Tuple[int, datetime]]:
        """Get active session info"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT id, check_in FROM work_sessions WHERE user_id = ? AND check_out IS NULL ORDER BY check_in DESC LIMIT 1",
                (user_id,)
            )
            row = await cursor.fetchone()
            
            if not row:
                return None
            
            session_id, check_in_str = row
            check_in = self._to_local_tz(datetime.fromisoformat(check_in_str))
            return session_id, check_in
    
    async def get_week_hours(self, user_id: int, week_start: datetime = None) -> Tuple[float, List[dict]]:
        """Get total hours and sessions for current week (Monday to Sunday)"""
        if week_start is None:
            now = datetime.now(self.tz)
            # Get Monday of current week
            week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        
        week_end = week_start + timedelta(days=7)
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT id, check_in, check_out 
                FROM work_sessions 
                WHERE user_id = ? AND check_in >= ? AND check_in < ?
                ORDER BY check_in DESC
            """, (user_id, week_start, week_end))
            
            rows = await cursor.fetchall()
            
            total_hours = 0
            sessions = []
            
            for row in rows:
                session_id, check_in_str, check_out_str = row
                check_in = self._to_local_tz(datetime.fromisoformat(check_in_str))
                check_out = self._to_local_tz(datetime.fromisoformat(check_out_str)) if check_out_str else None
                
                duration = 0
                if check_out:
                    duration = (check_out - check_in).total_seconds() / 3600
                    total_hours += duration
                
                sessions.append({
                    'id': session_id,
                    'check_in': check_in,
                    'check_out': check_out,
                    'duration': duration
                })
            
            return total_hours, sessions
    
    async def get_all_sessions(self, user_id: int, limit: int = 50) -> List[dict]:
        """Get all work sessions"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT id, check_in, check_out 
                FROM work_sessions 
                WHERE user_id = ?
                ORDER BY check_in DESC
                LIMIT ?
            """, (user_id, limit))
            
            rows = await cursor.fetchall()
            sessions = []
            
            for row in rows:
                session_id, check_in_str, check_out_str = row
                check_in = self._to_local_tz(datetime.fromisoformat(check_in_str))
                check_out = self._to_local_tz(datetime.fromisoformat(check_out_str)) if check_out_str else None
                
                duration = 0
                if check_out:
                    duration = (check_out - check_in).total_seconds() / 3600
                
                sessions.append({
                    'id': session_id,
                    'check_in': check_in,
                    'check_out': check_out,
                    'duration': duration
                })
            
            return sessions
    
    async def update_session(self, session_id: int, check_in: datetime = None, check_out: datetime = None) -> bool:
        """Update a session's check-in or check-out time"""
        # Round times to minutes (discard seconds and microseconds)
        if check_in:
            check_in = check_in.replace(second=0, microsecond=0)
        if check_out:
            check_out = check_out.replace(second=0, microsecond=0)
            
        async with aiosqlite.connect(self.db_path) as db:
            if check_in and check_out:
                await db.execute(
                    "UPDATE work_sessions SET check_in = ?, check_out = ?, updated_at = ? WHERE id = ?",
                    (check_in, check_out, datetime.now(self.tz), session_id)
                )
            elif check_in:
                await db.execute(
                    "UPDATE work_sessions SET check_in = ?, updated_at = ? WHERE id = ?",
                    (check_in, datetime.now(self.tz), session_id)
                )
            elif check_out:
                await db.execute(
                    "UPDATE work_sessions SET check_out = ?, updated_at = ? WHERE id = ?",
                    (check_out, datetime.now(self.tz), session_id)
                )
            else:
                return False
            
            await db.commit()
            return True
    
    async def delete_session(self, session_id: int) -> bool:
        """Delete a session"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM work_sessions WHERE id = ?", (session_id,))
            await db.commit()
            return True
    
    async def add_reminder(self, user_id: int, session_id: int, reminder_time: datetime) -> int:
        """Add a reminder for a session"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "INSERT INTO reminders (user_id, session_id, reminder_time) VALUES (?, ?, ?)",
                (user_id, session_id, reminder_time)
            )
            reminder_id = cursor.lastrowid
            await db.commit()
            return reminder_id
    
    async def get_pending_reminders(self) -> List[dict]:
        """Get all pending reminders that should be sent"""
        now = datetime.now(self.tz)
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT r.id, r.user_id, r.session_id, r.reminder_time, ws.check_in
                FROM reminders r
                JOIN work_sessions ws ON r.session_id = ws.id
                WHERE r.sent = 0 AND r.reminder_time <= ? AND ws.check_out IS NULL
            """, (now,))
            
            rows = await cursor.fetchall()
            reminders = []
            
            for row in rows:
                reminder_id, user_id, session_id, reminder_time_str, check_in_str = row
                
                reminder_time = self._to_local_tz(datetime.fromisoformat(reminder_time_str))
                check_in = self._to_local_tz(datetime.fromisoformat(check_in_str))
                
                reminders.append({
                    'id': reminder_id,
                    'user_id': user_id,
                    'session_id': session_id,
                    'reminder_time': reminder_time,
                    'check_in': check_in
                })
            
            return reminders
    
    async def mark_reminder_sent(self, reminder_id: int):
        """Mark reminder as sent"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE reminders SET sent = 1 WHERE id = ?", (reminder_id,))
            await db.commit()
    
    async def add_time_off(self, user_id: int, start_date: Union[datetime, date], end_date: Union[datetime, date], off_type: str) -> int:
        """Add vacation or sick leave for a date range"""
        async with aiosqlite.connect(self.db_path) as db:
            count = 0
            # Convert to date if datetime object, otherwise use as is
            current_date = start_date.date() if hasattr(start_date, 'hour') else start_date
            end = end_date.date() if hasattr(end_date, 'hour') else end_date
            
            while current_date <= end:
                # Check if already exists
                cursor = await db.execute(
                    "SELECT id FROM time_off WHERE user_id = ? AND date = ?",
                    (user_id, current_date)
                )
                exists = await cursor.fetchone()
                
                if not exists:
                    await db.execute(
                        "INSERT INTO time_off (user_id, date, type) VALUES (?, ?, ?)",
                        (user_id, current_date, off_type)
                    )
                    count += 1
                
                current_date += timedelta(days=1)
            
            await db.commit()
            return count
    
    async def get_time_off_for_week(self, user_id: int, week_start: Union[datetime, date], week_end: Union[datetime, date]) -> List[dict]:
        """Get all time off entries for a specific week"""
        # Convert to date if datetime object, otherwise use as is
        start_d = week_start.date() if hasattr(week_start, 'hour') else week_start
        end_d = week_end.date() if hasattr(week_end, 'hour') else week_end
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT id, date, type
                FROM time_off
                WHERE user_id = ? AND date >= ? AND date <= ?
                ORDER BY date
            """, (user_id, start_d, end_d))
            
            rows = await cursor.fetchall()
            time_offs = []
            
            for row in rows:
                off_id, date_str, off_type = row
                time_offs.append({
                    'id': off_id,
                    'date': datetime.strptime(date_str, '%Y-%m-%d').date(),
                    'type': off_type
                })
            
            return time_offs
    
    async def get_all_time_off(self, user_id: int) -> List[dict]:
        """Get all time off entries"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT id, date, type
                FROM time_off
                WHERE user_id = ?
                ORDER BY date DESC
            """, (user_id,))
            
            rows = await cursor.fetchall()
            time_offs = []
            
            for row in rows:
                off_id, date_str, off_type = row
                time_offs.append({
                    'id': off_id,
                    'date': datetime.strptime(date_str, '%Y-%m-%d').date(),
                    'type': off_type
                })
            
            return time_offs
    
    async def delete_time_off(self, off_id: int) -> bool:
        """Delete a time off entry"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM time_off WHERE id = ?", (off_id,))
            await db.commit()
            return True


# Global database instance
db = Database()
