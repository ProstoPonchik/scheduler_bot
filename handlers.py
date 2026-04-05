from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from datetime import datetime, timedelta
import pytz

from database import db
from keyboards import (
    main_keyboard,
    details_keyboard,
    edit_sessions_keyboard,
    edit_session_keyboard,
    week_history_keyboard,
    time_off_type_keyboard,
    date_range_keyboard
)
from pdf_generator import pdf_generator
from reminder import schedule_reminder
from config import (
    TIMEZONE,
    ACCESS_MODE,
    ALLOWED_USER_IDS,
    TARGET_HOURS_PER_WEEK,
    TRACKING_START_DATE
)

router = Router()
tz = pytz.timezone(TIMEZONE)


class EditStates(StatesGroup):
    waiting_for_checkin = State()
    waiting_for_checkout = State()
    waiting_for_delete_confirmation = State()
    waiting_for_vacation_dates = State()
    waiting_for_sick_dates = State()
    waiting_for_date_range_start = State()
    waiting_for_date_range_end = State()
    waiting_for_custom_pdf_start = State()
    waiting_for_custom_pdf_end = State()


ACCESS_DENIED_TEXT = "⛔️ У вас немає доступу до цього бота."


def user_filter(event: Message | CallbackQuery) -> bool:
    """Allow all users in public mode, or check allowlist in restricted mode."""
    if ACCESS_MODE == "public":
        return True
    return bool(event.from_user and event.from_user.id in ALLOWED_USER_IDS)


async def ensure_access(event: Message | CallbackQuery) -> bool:
    """Validate access and return False after notifying unauthorized users."""
    if user_filter(event):
        return True

    if isinstance(event, CallbackQuery):
        await event.answer("⛔️ Немає доступу.", show_alert=True)
    else:
        await event.answer(ACCESS_DENIED_TEXT)
    return False


def format_duration(hours: float) -> str:
    """Format duration in hours to readable format"""
    h = int(hours)
    m = round((hours - h) * 60)
    return f"{h} год {m} хв"


@router.message(Command("start"))
async def cmd_start(message: Message):
    """Handle /start command"""
    if not await ensure_access(message):
        return
    
    has_active = await db.has_active_session(message.from_user.id)
    
    welcome_text = (
        "👋 <b>Привіт!</b>\n\n"
        "Це бот для відстеження робочих годин.\n\n"
        "<b>Доступні команди:</b>\n"
        "🟢 Check-in - почати робочу сесію\n"
        "🔴 Check-out - завершити робочу сесію\n"
        "📊 Години за тиждень - загальна кількість годин\n"
        "📋 Деталі - детальна таблиця з усіма записами\n"
        "✏️ Редагувати записи - змінити або видалити записи\n"
    )
    
    await message.answer(welcome_text, parse_mode="HTML", reply_markup=main_keyboard(has_active))


@router.message(Command("debug_timeoff"))
async def cmd_debug_timeoff(message: Message):
    """Debug command to show all time off records"""
    if not await ensure_access(message):
        return
    
    time_off_records = await db.get_all_time_off(message.from_user.id)
    
    if not time_off_records:
        await message.answer("🔍 Немає записів про відпустки/лікарняні")
        return
    
    text = "🔍 <b>Всі записи time_off:</b>\n\n"
    for record in time_off_records:
        emoji = "🏖" if record['type'] == 'vacation' else "🤒"
        text += f"{emoji} {record['date'].strftime('%d.%m.%Y')} - тип: <code>{record['type']}</code> (ID: {record['id']})\n"
    
    await message.answer(text, parse_mode="HTML")


@router.message(F.text == "🟢 Check-in")
async def handle_checkin(message: Message):
    """Handle check-in"""
    if not await ensure_access(message):
        return
    
    has_active = await db.has_active_session(message.from_user.id)
    
    if has_active:
        await message.answer(
            "⚠️ У тебе вже є активна сесія!\nСпершу зроби Check-out.",
            reply_markup=main_keyboard(True)
        )
        return
    
    session_id, check_in_time = await db.check_in(message.from_user.id)
    
    # Schedule reminder
    await schedule_reminder(message.from_user.id, session_id, check_in_time)
    
    time_str = check_in_time.strftime("%H:%M")
    await message.answer(
        f"✅ <b>Check-in успішний!</b>\n\n"
        f"⏰ Час: {time_str}\n"
        f"📝 Сесія #{session_id}\n\n"
        f"Не забудь зробити check-out!",
        parse_mode="HTML",
        reply_markup=main_keyboard(True)
    )


@router.message(F.text == "🔴 Check-out")
async def handle_checkout(message: Message):
    """Handle check-out"""
    if not await ensure_access(message):
        return
    
    result = await db.check_out(message.from_user.id)
    
    if not result:
        await message.answer(
            "⚠️ Немає активної сесії!\nСпершу зроби Check-in.",
            reply_markup=main_keyboard(False)
        )
        return
    
    check_in, check_out, duration = result
    
    check_in_str = check_in.strftime("%H:%M")
    check_out_str = check_out.strftime("%H:%M")
    duration_str = format_duration(duration)
    
    await message.answer(
        f"✅ <b>Check-out успішний!</b>\n\n"
        f"🟢 Check-in: {check_in_str}\n"
        f"🔴 Check-out: {check_out_str}\n"
        f"⏱ Тривалість: {duration_str}",
        parse_mode="HTML",
        reply_markup=main_keyboard(False)
    )


@router.message(F.text == "📊 Години за тиждень")
async def handle_week_hours(message: Message):
    """Show hours for current week"""
    if not await ensure_access(message):
        return
    
    now = datetime.now(tz)
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = week_start + timedelta(days=6, hours=23, minutes=59, seconds=59)
    
    total_hours, sessions = await db.get_week_hours(message.from_user.id, week_start)
    
    # Get time off for this week
    time_off = await db.get_time_off_for_week(
        message.from_user.id,
        week_start,
        week_end
    )
    
    # Create a dict of time off by date
    time_off_by_date = {}
    for t in time_off:
        time_off_by_date[t['date']] = t['type']
    
    # Group sessions by date
    sessions_by_date = {}
    for s in sessions:
        date_key = s['check_in'].date()
        if date_key not in sessions_by_date:
            sessions_by_date[date_key] = []
        sessions_by_date[date_key].append(s)
    
    week_start_str = week_start.strftime("%d.%m.%Y")
    week_end_str = week_end.strftime("%d.%m.%Y")
    
    text = (
        f"📊 <b>Тиждень {week_start_str} - {week_end_str}</b>\n\n"
    )
    
    # Days of week names in Ukrainian
    day_names = {
        0: "Понеділок",
        1: "Вівторок", 
        2: "Середа",
        3: "Четвер",
        4: "П'ятниця",
        5: "Субота",
        6: "Неділя"
    }
    
    total_worked = 0
    vacation_count = 0
    sick_count = 0
    
    # Show each day of the week
    for day_num in range(7):
        current_day = week_start + timedelta(days=day_num)
        date_key = current_day.date()
        day_name = day_names[day_num]
        date_str = current_day.strftime("%d.%m")
        
        text += f"<b>{day_name}</b> ({date_str})\n"
        
        # Check if there's time off for this day
        if date_key in time_off_by_date:
            if time_off_by_date[date_key] == 'vacation':
                text += f"  🏖 <i>Відпустка</i> (+4 год)\n"
                total_worked += 4
                vacation_count += 1
            elif time_off_by_date[date_key] == 'sick':
                text += f"  🤒 <i>Лікарняний</i> (+4 год)\n"
                total_worked += 4
                sick_count += 1
        # Check if there are work sessions for this day
        elif date_key in sessions_by_date:
            day_hours = 0
            for s in sessions_by_date[date_key]:
                if s['check_out']:
                    duration = (s['check_out'] - s['check_in']).total_seconds() / 3600
                    day_hours += duration
                    check_in_str = s['check_in'].strftime("%H:%M")
                    check_out_str = s['check_out'].strftime("%H:%M")
                    text += f"  ⏱ {check_in_str} - {check_out_str} ({duration:.1f} год)\n"
                else:
                    check_in_str = s['check_in'].strftime("%H:%M")
                    text += f"  ⏱ {check_in_str} - <i>активна</i>\n"
            
            if day_hours > 0:
                total_worked += day_hours
        else:
            text += f"  — <i>Вихідний</i>\n"
        
        text += "\n"
    
    # Summary
    text += "━━━━━━━━━━━━━━━━━━\n"
    text += f"⏱ <b>Всього годин:</b> {total_worked:.2f} год\n"
    text += f"🎯 <b>Ціль:</b> {TARGET_HOURS_PER_WEEK:.0f} год\n"
    
    difference = total_worked - TARGET_HOURS_PER_WEEK
    if difference >= 0:
        text += f"✅ <b>Різниця:</b> +{difference:.2f} год\n"
    else:
        text += f"⚠️ <b>Різниця:</b> {difference:.2f} год\n"
    
    if vacation_count > 0:
        text += f"\n🏖 Відпустка: {vacation_count} дн."
    if sick_count > 0:
        text += f"\n🤒 Лікарняний: {sick_count} дн."
    
    has_active = await db.has_active_session(message.from_user.id)
    await message.answer(text, parse_mode="HTML", reply_markup=main_keyboard(has_active))


@router.message(F.text == "📋 Деталі")
async def handle_details(message: Message):
    """Show detailed list of sessions"""
    if not await ensure_access(message):
        return
    
    now = datetime.now(tz)
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    
    total_hours, sessions = await db.get_week_hours(message.from_user.id, week_start)
    
    if not sessions:
        await message.answer(
            "📋 <b>Деталі</b>\n\n"
            "Немає записів за цей тиждень.",
            parse_mode="HTML"
        )
        return
    
    text = "📋 <b>Деталізація за тиждень:</b>\n\n"
    
    for session in reversed(sessions):
        check_in = session['check_in']
        check_out = session['check_out']
        
        date_str = check_in.strftime("%d.%m (%a)")
        check_in_str = check_in.strftime("%H:%M")
        check_out_str = check_out.strftime("%H:%M") if check_out else "—"
        
        if check_out:
            duration_str = format_duration(session['duration'])
            text += f"📅 {date_str}\n"
            text += f"   🟢 {check_in_str} → 🔴 {check_out_str}\n"
            text += f"   ⏱ {duration_str}\n\n"
        else:
            text += f"📅 {date_str}\n"
            text += f"   🟢 {check_in_str} → 🔴 (активна)\n\n"
    
    text += f"\n<b>Загалом:</b> {format_duration(total_hours)}"
    
    await message.answer(text, parse_mode="HTML", reply_markup=details_keyboard())


@router.callback_query(F.data == "generate_pdf")
async def generate_pdf_report(callback: CallbackQuery):
    """Generate PDF report"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    now = datetime.now(tz)
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = week_start + timedelta(days=6, hours=23, minutes=59, seconds=59)
    
    total_hours, sessions = await db.get_week_hours(callback.from_user.id, week_start)
    
    if not sessions:
        await callback.message.answer("⚠️ Немає даних для створення звіту.")
        return
    
    # Get time off information for the week
    time_off = await db.get_time_off_for_week(
        callback.from_user.id,
        week_start,
        week_end
    )
    vacation_days = sum(1 for t in time_off if t['type'] == 'vacation')
    sick_days = sum(1 for t in time_off if t['type'] == 'sick')
    
    await callback.message.answer("⏳ Генерую PDF звіт...")
    
    try:
        pdf_path = pdf_generator.generate_report(
            sessions, 
            total_hours, 
            week_start,
            vacation_days=vacation_days,
            sick_days=sick_days,
            time_off_data=time_off
        )
        pdf_file = FSInputFile(pdf_path)
        
        await callback.message.answer_document(
            pdf_file,
            caption="📄 Звіт за тиждень готовий!"
        )
    except Exception as e:
        await callback.message.answer(f"❌ Помилка при генерації PDF: {str(e)}")


@router.message(F.text == "📄 PDF за період")
async def start_custom_pdf(message: Message, state: FSMContext):
    """Start custom PDF generation process"""
    if not await ensure_access(message):
        return
    
    await state.set_state(EditStates.waiting_for_custom_pdf_start)
    
    await message.answer(
        "📄 <b>PDF звіт за період</b>\n\n"
        "Введіть <b>початкову</b> дату періоду у форматі <code>ДД.ММ.РРРР</code>\n"
        "Наприклад: <code>01.11.2025</code>",
        parse_mode="HTML"
    )


@router.message(EditStates.waiting_for_custom_pdf_start)
async def process_custom_pdf_start(message: Message, state: FSMContext):
    """Process custom PDF start date"""
    if not await ensure_access(message):
        return
    
    try:
        start_date = datetime.strptime(message.text.strip(), "%d.%m.%Y")
        start_date = tz.localize(start_date.replace(hour=0, minute=0, second=0, microsecond=0))
        
        # Check if date is not in the future
        if start_date > datetime.now(tz):
            await message.answer(
                "❌ Не можна вказувати майбутню дату!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        await state.update_data(pdf_start_date=start_date)
        await state.set_state(EditStates.waiting_for_custom_pdf_end)
        
        await message.answer(
            f"📄 <b>PDF звіт за період</b>\n\n"
            f"Початкова дата: {start_date.strftime('%d.%m.%Y')}\n\n"
            f"Тепер введіть <b>кінцеву</b> дату періоду у форматі <code>ДД.ММ.РРРР</code>\n"
            f"Наприклад: <code>07.11.2025</code>",
            parse_mode="HTML"
        )
        
    except ValueError:
        await message.answer(
            "❌ Невірний формат дати! Використовуй формат <code>ДД.ММ.РРРР</code>",
            parse_mode="HTML"
        )


@router.message(EditStates.waiting_for_custom_pdf_end)
async def process_custom_pdf_end(message: Message, state: FSMContext):
    """Process custom PDF end date and generate report"""
    if not await ensure_access(message):
        return
    
    try:
        end_date = datetime.strptime(message.text.strip(), "%d.%m.%Y")
        end_date = tz.localize(end_date.replace(hour=23, minute=59, second=59, microsecond=999999))
        
        data = await state.get_data()
        start_date = data['pdf_start_date']
        
        # Validate end date
        if end_date > datetime.now(tz):
            await message.answer(
                "❌ Не можна вказувати майбутню дату!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        if end_date < start_date:
            await message.answer(
                "❌ Кінцева дата не може бути раніше початкової!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        # Get all sessions for the period
        all_sessions = await db.get_all_sessions(message.from_user.id)
        period_sessions = [
            s for s in all_sessions
            if s['check_in'] >= start_date and s['check_in'] <= end_date and s['check_out']
        ]
        
        if not period_sessions:
            await message.answer(
                f"⚠️ Немає даних за період {start_date.strftime('%d.%m.%Y')} - {end_date.strftime('%d.%m.%Y')}",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        # Calculate total hours
        total_hours = sum(
            (s['check_out'] - s['check_in']).total_seconds() / 3600
            for s in period_sessions
        )
        
        # Add duration field to sessions
        for s in period_sessions:
            s['duration'] = (s['check_out'] - s['check_in']).total_seconds() / 3600
        
        # Get time off for the period
        time_off = await db.get_time_off_for_week(
            message.from_user.id,
            start_date,
            end_date
        )
        vacation_days = sum(1 for t in time_off if t['type'] == 'vacation')
        sick_days = sum(1 for t in time_off if t['type'] == 'sick')
        
        # Add time off hours to total
        total_hours += vacation_days * 4
        total_hours += sick_days * 4
        
        await message.answer("⏳ Генерую PDF звіт...")
        
        try:
            pdf_path = pdf_generator.generate_report(
                period_sessions,
                total_hours,
                start_date,
                vacation_days=vacation_days,
                sick_days=sick_days,
                end_date=end_date,
                time_off_data=time_off
            )
            pdf_file = FSInputFile(pdf_path)
            
            days_count = (end_date - start_date).days + 1
            
            await message.answer_document(
                pdf_file,
                caption=f"📄 Звіт за період {start_date.strftime('%d.%m.%Y')} - {end_date.strftime('%d.%m.%Y')}\n"
                        f"📅 Днів: {days_count}\n"
                        f"⏱ Всього годин: {total_hours:.2f}",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
        except Exception as e:
            await message.answer(
                f"❌ Помилка при генерації PDF: {str(e)}",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
        
        await state.clear()
        
    except ValueError:
        await message.answer(
            "❌ Невірний формат дати! Використовуй формат <code>ДД.ММ.РРРР</code>",
            parse_mode="HTML"
        )


@router.message(F.text == "✏️ Редагувати записи")
async def handle_edit_sessions(message: Message):
    """Show sessions for editing"""
    if not await ensure_access(message):
        return
    
    sessions = await db.get_all_sessions(message.from_user.id, limit=10)
    
    if not sessions:
        await message.answer("Немає записів для редагування.")
        return
    
    text = "✏️ <b>Редагування записів</b>\n\nОбери запис для редагування:"
    
    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=edit_sessions_keyboard(sessions)
    )


@router.callback_query(F.data.startswith("edit_") & ~F.data.startswith("edit_checkin_") & ~F.data.startswith("edit_checkout_") & ~F.data.startswith("edit_back"))
async def show_edit_options(callback: CallbackQuery):
    """Show edit options for a session"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    session_id = int(callback.data.split("_")[1])
    
    # Get session details
    sessions = await db.get_all_sessions(callback.from_user.id)
    session = next((s for s in sessions if s['id'] == session_id), None)
    
    if not session:
        await callback.message.edit_text("❌ Запис не знайдено.")
        return
    
    check_in_str = session['check_in'].strftime("%d.%m.%Y %H:%M")
    check_out_str = session['check_out'].strftime("%d.%m.%Y %H:%M") if session['check_out'] else "—"
    duration_str = format_duration(session['duration']) if session['check_out'] else "—"
    
    text = (
        f"📝 <b>Редагування запису #{session_id}</b>\n\n"
        f"🟢 Check-in: {check_in_str}\n"
        f"🔴 Check-out: {check_out_str}\n"
        f"⏱ Тривалість: {duration_str}\n\n"
        f"Що бажаєш змінити?"
    )
    
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=edit_session_keyboard(session_id)
    )


@router.callback_query(F.data.startswith("edit_checkin_"))
async def edit_checkin_time(callback: CallbackQuery, state: FSMContext):
    """Start editing check-in time"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    session_id = int(callback.data.split("_")[2])
    
    await state.update_data(session_id=session_id, edit_type="checkin")
    await state.set_state(EditStates.waiting_for_checkin)
    
    await callback.message.edit_text(
        "✏️ Введи новий час check-in у форматі:\n\n"
        "<code>ДД.ММ.РРРР ГГ:ХХ</code>\n\n"
        "Наприклад: <code>08.11.2025 09:30</code>",
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("edit_checkout_"))
async def edit_checkout_time(callback: CallbackQuery, state: FSMContext):
    """Start editing check-out time"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    session_id = int(callback.data.split("_")[2])
    
    await state.update_data(session_id=session_id, edit_type="checkout")
    await state.set_state(EditStates.waiting_for_checkout)
    
    await callback.message.edit_text(
        "✏️ Введи новий час check-out у форматі:\n\n"
        "<code>ДД.ММ.РРРР ГГ:ХХ</code>\n\n"
        "Наприклад: <code>08.11.2025 18:00</code>",
        parse_mode="HTML"
    )


@router.message(EditStates.waiting_for_checkin)
async def process_checkin_edit(message: Message, state: FSMContext):
    """Process check-in time edit"""
    if not await ensure_access(message):
        return
    
    try:
        new_time = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M")
        new_time = tz.localize(new_time)
        
        # Validate: check-in cannot be in the future
        if new_time > datetime.now(tz):
            await message.answer(
                "❌ Check-in не може бути у майбутньому!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        data = await state.get_data()
        session_id = data['session_id']
        
        # Get current session to check check-out time
        sessions = await db.get_all_sessions(message.from_user.id)
        session = next((s for s in sessions if s['id'] == session_id), None)
        
        if not session:
            await message.answer(
                "❌ Запис не знайдено!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        # Validate: check-in must be before check-out
        if session['check_out'] and new_time >= session['check_out']:
            await message.answer(
                "❌ Check-in має бути раніше ніж check-out!\n"
                f"Check-out: {session['check_out'].strftime('%d.%m.%Y %H:%M')}",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        await db.update_session(session_id, check_in=new_time)
        
        await message.answer(
            f"✅ Check-in оновлено!\n"
            f"Новий час: {new_time.strftime('%d.%m.%Y %H:%M')}",
            reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
        )
        
        await state.clear()
    except ValueError:
        await message.answer(
            "❌ Неправильний формат!\n"
            "Використовуй: <code>ДД.ММ.РРРР ГГ:ХХ</code>",
            parse_mode="HTML"
        )


@router.message(EditStates.waiting_for_checkout)
async def process_checkout_edit(message: Message, state: FSMContext):
    """Process check-out time edit"""
    if not await ensure_access(message):
        return
    
    try:
        new_time = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M")
        new_time = tz.localize(new_time)
        
        # Validate: check-out cannot be in the future
        if new_time > datetime.now(tz):
            await message.answer(
                "❌ Check-out не може бути у майбутньому!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        data = await state.get_data()
        session_id = data['session_id']
        
        # Get current session to check check-in time
        sessions = await db.get_all_sessions(message.from_user.id)
        session = next((s for s in sessions if s['id'] == session_id), None)
        
        if not session:
            await message.answer(
                "❌ Запис не знайдено!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        # Validate: check-out must be after check-in
        if new_time <= session['check_in']:
            await message.answer(
                "❌ Check-out має бути пізніше ніж check-in!\n"
                f"Check-in: {session['check_in'].strftime('%d.%m.%Y %H:%M')}",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        await db.update_session(session_id, check_out=new_time)
        
        await message.answer(
            f"✅ Check-out оновлено!\n"
            f"Новий час: {new_time.strftime('%d.%m.%Y %H:%M')}",
            reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
        )
        
        await state.clear()
    except ValueError:
        await message.answer(
            "❌ Неправильний формат!\n"
            "Використовуй: <code>ДД.ММ.РРРР ГГ:ХХ</code>",
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("delete_"))
async def start_delete(callback: CallbackQuery, state: FSMContext):
    """Ask for deletion confirmation via text"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    session_id = int(callback.data.split("_")[1])
    
    # Get session details
    sessions = await db.get_all_sessions(callback.from_user.id)
    session = next((s for s in sessions if s['id'] == session_id), None)
    
    if not session:
        await callback.message.edit_text("❌ Запис не знайдено.")
        return
    
    check_in_str = session['check_in'].strftime("%d.%m.%Y %H:%M")
    check_out_str = session['check_out'].strftime("%d.%m.%Y %H:%M") if session['check_out'] else "—"
    
    await state.update_data(session_id=session_id)
    await state.set_state(EditStates.waiting_for_delete_confirmation)
    
    await callback.message.edit_text(
        f"⚠️ <b>Видалення запису #{session_id}</b>\n\n"
        f"🟢 Check-in: {check_in_str}\n"
        f"🔴 Check-out: {check_out_str}\n\n"
        f"Щоб підтвердити видалення, напиши:\n"
        f"<code>ПІДТВЕРДЖУЮ</code>",
        parse_mode="HTML"
    )


@router.message(EditStates.waiting_for_delete_confirmation)
async def process_delete_confirmation(message: Message, state: FSMContext):
    """Process deletion confirmation"""
    if not await ensure_access(message):
        return
    
    if message.text.strip().upper() == "ПІДТВЕРДЖУЮ":
        data = await state.get_data()
        session_id = data['session_id']
        
        await db.delete_session(session_id)
        
        await message.answer(
            f"✅ Запис #{session_id} успішно видалено!",
            reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
        )
        
        await state.clear()
    else:
        await message.answer(
            "❌ Видалення скасовано.\n"
            "Введи <code>ПІДТВЕРДЖУЮ</code> для підтвердження або використай головне меню.",
            parse_mode="HTML"
        )


# Helper functions for balance and history
async def calculate_balance(user_id: int) -> dict:
    """Calculate hours balance from tracking start date"""
    start_date = tz.localize(datetime.strptime(TRACKING_START_DATE, '%Y-%m-%d'))
    current_date = datetime.now(tz)
    
    # Calculate number of weeks passed
    days_passed = (current_date - start_date).days
    weeks_passed = days_passed / 7
    
    # Calculate expected hours
    expected_hours = weeks_passed * TARGET_HOURS_PER_WEEK
    
    # Get actual worked hours
    sessions = await db.get_all_sessions(user_id)
    actual_hours = sum(
        (s['check_out'] - s['check_in']).total_seconds() / 3600
        for s in sessions
        if s['check_out'] and s['check_in'] >= start_date
    )
    
    # Get time off adjustments - both vacation and sick add 4 hours to actual
    time_off_records = await db.get_all_time_off(user_id)
    vacation_bonus = 0
    sick_bonus = 0
    
    start_date_only = start_date.date() if hasattr(start_date, 'hour') else start_date
    
    for record in time_off_records:
        if record['date'] >= start_date_only:
            if record['type'] == 'vacation':
                vacation_bonus += 4  # Add 4 hours for vacation day
            elif record['type'] == 'sick':
                sick_bonus += 4  # Add 4 hours for sick day
    
    # Add vacation and sick leave bonus to actual hours
    actual_hours += vacation_bonus
    actual_hours += sick_bonus
    
    balance = actual_hours - expected_hours
    
    return {
        'expected': expected_hours,
        'actual': actual_hours,
        'balance': balance,
        'weeks_passed': weeks_passed,
        'vacation_days': vacation_bonus / 4,
        'sick_days': sick_bonus / 4
    }


async def get_last_n_weeks(n: int = 4) -> list:
    """Get list of last N weeks with start and end dates"""
    current_date = datetime.now(tz)
    weeks = []
    
    for i in range(n):
        # Calculate start of week (Monday)
        days_back = current_date.weekday() + (i * 7)
        week_start = (current_date - timedelta(days=days_back)).replace(hour=0, minute=0, second=0, microsecond=0)
        week_end = week_start + timedelta(days=6, hours=23, minutes=59, seconds=59)
        
        weeks.append({
            'start': week_start,
            'end': week_end,
            'number': i + 1
        })
    
    return weeks


# Handler for balance button
@router.message(F.text == "📈 Загальний баланс")
async def show_balance(message: Message):
    """Show total hours balance"""
    if not await ensure_access(message):
        return
    
    balance_info = await calculate_balance(message.from_user.id)
    
    balance_emoji = "✅" if balance_info['balance'] >= 0 else "⚠️"
    balance_sign = "+" if balance_info['balance'] >= 0 else ""
    
    text = (
        f"📊 <b>Загальний баланс годин</b>\n\n"
        f"📅 Відстеження з: {TRACKING_START_DATE}\n"
        f"📈 Тижнів пройдено: {balance_info['weeks_passed']:.1f}\n\n"
        f"⏱ Очікувано годин: <b>{balance_info['expected']:.2f}</b>\n"
        f"✅ Відпрацьовано: <b>{balance_info['actual']:.2f}</b>\n\n"
    )
    
    if balance_info['vacation_days'] > 0:
        text += f"🏖 Днів відпустки: {int(balance_info['vacation_days'])} (+{balance_info['vacation_days'] * 4:.0f} год)\n"
    
    if balance_info['sick_days'] > 0:
        text += f"🤒 Днів лікарняного: {int(balance_info['sick_days'])} (+{balance_info['sick_days'] * 4:.0f} год)\n"
    
    if balance_info['vacation_days'] > 0 or balance_info['sick_days'] > 0:
        text += "\n"
    
    text += f"{balance_emoji} <b>Баланс: {balance_sign}{balance_info['balance']:.2f} год</b>"
    
    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
    )


# Handler for week history button
@router.message(F.text == "📅 Історія тижнів")
async def show_week_history(message: Message):
    """Show last 4 weeks history"""
    if not await ensure_access(message):
        return
    
    weeks = await get_last_n_weeks(4)
    
    await message.answer(
        "📅 <b>Виберіть тиждень для перегляду:</b>",
        parse_mode="HTML",
        reply_markup=week_history_keyboard(weeks)
    )


# Handler for week selection
@router.callback_query(F.data.startswith("week_"))
async def show_week_details(callback: CallbackQuery):
    """Show details for selected week"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    week_date_str = callback.data.split("_")[1]
    week_start = tz.localize(datetime.strptime(week_date_str, '%Y%m%d'))
    week_end = week_start + timedelta(days=6, hours=23, minutes=59, seconds=59)
    
    # Get sessions for this week
    sessions = await db.get_all_sessions(callback.from_user.id)
    week_sessions = [
        s for s in sessions
        if s['check_in'] >= week_start and s['check_in'] <= week_end and s['check_out']
    ]
    
    # Get time off for this week
    time_off = await db.get_time_off_for_week(
        callback.from_user.id,
        week_start,
        week_end
    )
    
    # Create a dict of time off by date
    time_off_by_date = {}
    for t in time_off:
        time_off_by_date[t['date']] = t['type']
    
    # Group sessions by date
    sessions_by_date = {}
    for s in week_sessions:
        date_key = s['check_in'].date()
        if date_key not in sessions_by_date:
            sessions_by_date[date_key] = []
        sessions_by_date[date_key].append(s)
    
    text = (
        f"📊 <b>Тиждень {week_start.strftime('%d.%m')} - {week_end.strftime('%d.%m.%Y')}</b>\n\n"
    )
    
    # Days of week names in Ukrainian
    day_names = {
        0: "Понеділок",
        1: "Вівторок",
        2: "Середа",
        3: "Четвер",
        4: "П'ятниця",
        5: "Субота",
        6: "Неділя"
    }
    
    total_worked = 0
    vacation_count = 0
    sick_count = 0
    
    # Show each day of the week
    for day_num in range(7):
        current_day = week_start + timedelta(days=day_num)
        date_key = current_day.date()
        day_name = day_names[day_num]
        date_str = current_day.strftime("%d.%m")
        
        text += f"<b>{day_name}</b> ({date_str})\n"
        
        # Check if there's time off for this day
        if date_key in time_off_by_date:
            if time_off_by_date[date_key] == 'vacation':
                text += f"  🏖 <i>Відпустка</i> (+4 год)\n"
                total_worked += 4
                vacation_count += 1
            elif time_off_by_date[date_key] == 'sick':
                text += f"  🤒 <i>Лікарняний</i> (+4 год)\n"
                total_worked += 4
                sick_count += 1
        # Check if there are work sessions for this day
        elif date_key in sessions_by_date:
            day_hours = 0
            for s in sessions_by_date[date_key]:
                duration = (s['check_out'] - s['check_in']).total_seconds() / 3600
                day_hours += duration
                check_in_str = s['check_in'].strftime("%H:%M")
                check_out_str = s['check_out'].strftime("%H:%M")
                text += f"  🟢 {check_in_str} - {check_out_str} ({duration:.1f} год)\n"
            
            if day_hours > 0:
                total_worked += day_hours
        else:
            text += f"  — <i>Вихідний</i>\n"
        
        text += "\n"
    
    # Summary
    text += "━━━━━━━━━━━━━━━━━━\n"
    text += f"⏱ <b>Всього годин:</b> {total_worked:.2f} год\n"
    text += f"🎯 <b>Ціль:</b> {TARGET_HOURS_PER_WEEK:.0f} год\n"
    
    difference = total_worked - TARGET_HOURS_PER_WEEK
    if difference >= 0:
        text += f"✅ <b>Різниця:</b> +{difference:.2f} год\n"
    else:
        text += f"⚠️ <b>Різниця:</b> {difference:.2f} год\n"
    
    if vacation_count > 0:
        text += f"\n🏖 Відпустка: {vacation_count} дн."
    if sick_count > 0:
        text += f"\n🤒 Лікарняний: {sick_count} дн."
    
    await callback.message.edit_text(
        text,
        parse_mode="HTML"
    )


# Handler for vacation button
@router.message(F.text == "🏖 Відпустка")
async def start_vacation_entry(message: Message, state: FSMContext):
    """Start vacation entry process"""
    if not await ensure_access(message):
        return
    
    # Set vacation type in state
    await state.update_data(timeoff_type='vacation')
    
    await message.answer(
        "🏖 <b>Відпустка</b>\n\n"
        "Виберіть тип запису:",
        parse_mode="HTML",
        reply_markup=date_range_keyboard()
    )


# Handler for sick leave button
@router.message(F.text == "🤒 Лікарняний")
async def start_sick_entry(message: Message, state: FSMContext):
    """Start sick leave entry process"""
    if not await ensure_access(message):
        return
    
    # Set sick leave type in state
    await state.update_data(timeoff_type='sick')
    
    await message.answer(
        "🤒 <b>Лікарняний</b>\n\n"
        "Виберіть тип запису:",
        parse_mode="HTML",
        reply_markup=date_range_keyboard()
    )


# Handler for vacation single day
@router.callback_query(F.data == "timeoff_vacation")
async def vacation_type_selected(callback: CallbackQuery, state: FSMContext):
    """Vacation type selected"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    await state.update_data(timeoff_type='vacation')
    
    # Check what was the previous action (from vacation or sick button)
    await callback.message.edit_text(
        "🏖 <b>Відпустка</b>\n\n"
        "Виберіть тип запису:",
        parse_mode="HTML",
        reply_markup=date_range_keyboard()
    )


# Handler for sick leave type
@router.callback_query(F.data == "timeoff_sick")
async def sick_type_selected(callback: CallbackQuery, state: FSMContext):
    """Sick leave type selected"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    await state.update_data(timeoff_type='sick')
    
    await callback.message.edit_text(
        "🤒 <b>Лікарняний</b>\n\n"
        "Виберіть тип запису:",
        parse_mode="HTML",
        reply_markup=date_range_keyboard()
    )


# Handler for single day selection
@router.callback_query(F.data == "range_single")
async def single_day_selected(callback: CallbackQuery, state: FSMContext):
    """Single day selected"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    data = await state.get_data()
    timeoff_type = data.get('timeoff_type', 'vacation')
    
    emoji = "🏖" if timeoff_type == "vacation" else "🤒"
    type_name = "Відпустка" if timeoff_type == "vacation" else "Лікарняний"
    
    await state.set_state(EditStates.waiting_for_vacation_dates if timeoff_type == "vacation" else EditStates.waiting_for_sick_dates)
    await state.update_data(range_type='single')
    
    await callback.message.edit_text(
        f"{emoji} <b>{type_name}</b>\n\n"
        f"Введіть дату у форматі <code>ДД.ММ.РРРР</code>\n"
        f"Наприклад: <code>15.01.2025</code>",
        parse_mode="HTML"
    )


# Handler for date range selection
@router.callback_query(F.data == "range_multiple")
async def date_range_selected(callback: CallbackQuery, state: FSMContext):
    """Date range selected"""
    if not await ensure_access(callback):
        return
    await callback.answer()
    
    data = await state.get_data()
    timeoff_type = data.get('timeoff_type', 'vacation')
    
    emoji = "🏖" if timeoff_type == "vacation" else "🤒"
    type_name = "Відпустка" if timeoff_type == "vacation" else "Лікарняний"
    
    await state.set_state(EditStates.waiting_for_date_range_start)
    await state.update_data(range_type='multiple')
    
    await callback.message.edit_text(
        f"{emoji} <b>{type_name}</b>\n\n"
        f"Введіть <b>початкову</b> дату у форматі <code>ДД.ММ.РРРР</code>\n"
        f"Наприклад: <code>15.01.2025</code>",
        parse_mode="HTML"
    )


# Handler for vacation single date input
@router.message(EditStates.waiting_for_vacation_dates)
async def process_vacation_date(message: Message, state: FSMContext):
    """Process vacation date input"""
    if not await ensure_access(message):
        return
    
    try:
        date_obj = datetime.strptime(message.text.strip(), "%d.%m.%Y").date()
        
        # Check if date is not in the future
        if date_obj > datetime.now(tz).date():
            await message.answer(
                "❌ Не можна вказувати майбутню дату!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        # Add vacation day to database
        await db.add_time_off(message.from_user.id, date_obj, date_obj, 'vacation')
        
        await message.answer(
            f"✅ Відпустку на {date_obj.strftime('%d.%m.%Y')} додано!\n"
            f"➕ Автоматично додано 4 години до балансу.",
            reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
        )
        
        await state.clear()
        
    except ValueError:
        await message.answer(
            "❌ Невірний формат дати! Використовуй формат <code>ДД.ММ.РРРР</code>",
            parse_mode="HTML"
        )


# Handler for sick leave single date input
@router.message(EditStates.waiting_for_sick_dates)
async def process_sick_date(message: Message, state: FSMContext):
    """Process sick leave date input"""
    if not await ensure_access(message):
        return
    
    try:
        date_obj = datetime.strptime(message.text.strip(), "%d.%m.%Y").date()
        
        # Check if date is not in the future
        if date_obj > datetime.now(tz).date():
            await message.answer(
                "❌ Не можна вказувати майбутню дату!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        # Add sick leave day to database
        await db.add_time_off(message.from_user.id, date_obj, date_obj, 'sick')
        
        await message.answer(
            f"✅ Лікарняний на {date_obj.strftime('%d.%m.%Y')} додано!\n"
            f"➕ Автоматично додано 4 години до балансу.",
            reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
        )
        
        await state.clear()
        
    except ValueError:
        await message.answer(
            "❌ Невірний формат дати! Використовуй формат <code>ДД.ММ.РРРР</code>",
            parse_mode="HTML"
        )


# Handler for date range start
@router.message(EditStates.waiting_for_date_range_start)
async def process_date_range_start(message: Message, state: FSMContext):
    """Process date range start input"""
    if not await ensure_access(message):
        return
    
    try:
        date_obj = datetime.strptime(message.text.strip(), "%d.%m.%Y").date()
        
        # Check if date is not in the future
        if date_obj > datetime.now(tz).date():
            await message.answer(
                "❌ Не можна вказувати майбутню дату!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        await state.update_data(start_date=date_obj)
        await state.set_state(EditStates.waiting_for_date_range_end)
        
        data = await state.get_data()
        timeoff_type = data.get('timeoff_type', 'vacation')
        emoji = "🏖" if timeoff_type == "vacation" else "🤒"
        type_name = "Відпустка" if timeoff_type == "vacation" else "Лікарняний"
        
        await message.answer(
            f"{emoji} <b>{type_name}</b>\n\n"
            f"Початкова дата: {date_obj.strftime('%d.%m.%Y')}\n\n"
            f"Тепер введіть <b>кінцеву</b> дату у форматі <code>ДД.ММ.РРРР</code>\n"
            f"Наприклад: <code>20.01.2025</code>",
            parse_mode="HTML"
        )
        
    except ValueError:
        await message.answer(
            "❌ Невірний формат дати! Використовуй формат <code>ДД.ММ.РРРР</code>",
            parse_mode="HTML"
        )


# Handler for date range end
@router.message(EditStates.waiting_for_date_range_end)
async def process_date_range_end(message: Message, state: FSMContext):
    """Process date range end input"""
    if not await ensure_access(message):
        return
    
    try:
        end_date = datetime.strptime(message.text.strip(), "%d.%m.%Y").date()
        
        data = await state.get_data()
        start_date = data['start_date']
        timeoff_type = data.get('timeoff_type', 'vacation')
        
        # Validate end date
        if end_date > datetime.now(tz).date():
            await message.answer(
                "❌ Не можна вказувати майбутню дату!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        if end_date < start_date:
            await message.answer(
                "❌ Кінцева дата не може бути раніше початкової!",
                reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
            )
            await state.clear()
            return
        
        # Add all days in range to database
        current_date = start_date
        days_count = 0
        
        while current_date <= end_date:
            await db.add_time_off(message.from_user.id, current_date, current_date, timeoff_type)
            current_date += timedelta(days=1)
            days_count += 1
        
        emoji = "🏖" if timeoff_type == "vacation" else "🤒"
        type_name = "Відпустку" if timeoff_type == "vacation" else "Лікарняний"
        
        # Both vacation and sick add hours to balance
        adjustment_text = f"➕ Автоматично додано {days_count * 4} годин до балансу."
        
        await message.answer(
            f"✅ {type_name} з {start_date.strftime('%d.%m.%Y')} по {end_date.strftime('%d.%m.%Y')} додано!\n"
            f"📅 Всього днів: {days_count}\n"
            f"{adjustment_text}",
            reply_markup=main_keyboard(await db.has_active_session(message.from_user.id))
        )
        
        await state.clear()
        
    except ValueError:
        await message.answer(
            "❌ Невірний формат дати! Використовуй формат <code>ДД.ММ.РРРР</code>",
            parse_mode="HTML"
        )
