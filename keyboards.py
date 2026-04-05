from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def main_keyboard(has_active_session: bool = False) -> ReplyKeyboardMarkup:
    """Main keyboard with Check-in/Check-out and statistics buttons"""
    keyboard = []
    
    if has_active_session:
        keyboard.append([KeyboardButton(text="🔴 Check-out")])
    else:
        keyboard.append([KeyboardButton(text="🟢 Check-in")])
    
    keyboard.append([
        KeyboardButton(text="📊 Години за тиждень"),
        KeyboardButton(text="📋 Деталі")
    ])
    
    keyboard.append([
        KeyboardButton(text="📈 Загальний баланс"),
        KeyboardButton(text="📅 Історія тижнів")
    ])
    
    keyboard.append([
        KeyboardButton(text="🏖 Відпустка"),
        KeyboardButton(text="🤒 Лікарняний")
    ])
    
    keyboard.append([
        KeyboardButton(text="📄 PDF за період"),
        KeyboardButton(text="✏️ Редагувати записи")
    ])
    
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def details_keyboard() -> InlineKeyboardMarkup:
    """Keyboard for details view with PDF generation option"""
    keyboard = [
        [InlineKeyboardButton(text="📄 Згенерувати PDF звіт", callback_data="generate_pdf")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def edit_sessions_keyboard(sessions: list) -> InlineKeyboardMarkup:
    """Keyboard for editing sessions"""
    keyboard = []
    
    for session in sessions[:10]:  # Show last 10 sessions
        session_id = session['id']
        check_in = session['check_in'].strftime("%d.%m %H:%M")
        check_out = session['check_out'].strftime("%H:%M") if session['check_out'] else "—"
        
        button_text = f"#{session_id}: {check_in} — {check_out}"
        keyboard.append([InlineKeyboardButton(text=button_text, callback_data=f"edit_{session_id}")])
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def edit_session_keyboard(session_id: int) -> InlineKeyboardMarkup:
    """Keyboard for editing a specific session"""
    keyboard = [
        [InlineKeyboardButton(text="✏️ Змінити Check-in", callback_data=f"edit_checkin_{session_id}")],
        [InlineKeyboardButton(text="✏️ Змінити Check-out", callback_data=f"edit_checkout_{session_id}")],
        [InlineKeyboardButton(text="🗑 Видалити запис", callback_data=f"delete_{session_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def week_history_keyboard(weeks: list) -> InlineKeyboardMarkup:
    """Keyboard for selecting week history"""
    keyboard = []
    
    for week_info in weeks:
        week_start = week_info['start']
        week_end = week_info['end']
        button_text = f"{week_start.strftime('%d.%m')} - {week_end.strftime('%d.%m.%Y')}"
        callback_data = f"week_{week_start.strftime('%Y%m%d')}"
        keyboard.append([InlineKeyboardButton(text=button_text, callback_data=callback_data)])
    
    keyboard.append([InlineKeyboardButton(text="📄 PDF за весь період", callback_data="pdf_all_time")])
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def time_off_type_keyboard() -> InlineKeyboardMarkup:
    """Keyboard for selecting time off type"""
    keyboard = [
        [InlineKeyboardButton(text="🏖 Відпустка", callback_data="timeoff_vacation")],
        [InlineKeyboardButton(text="🤒 Лікарняний", callback_data="timeoff_sick")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def date_range_keyboard() -> InlineKeyboardMarkup:
    """Keyboard for selecting single day or date range"""
    keyboard = [
        [InlineKeyboardButton(text="📅 Один день", callback_data="range_single")],
        [InlineKeyboardButton(text="📆 Проміжок днів", callback_data="range_multiple")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)



