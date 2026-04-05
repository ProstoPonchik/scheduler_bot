import os
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer


class PDFGenerator:
    # Font configuration
    FONT_NAME = 'Helvetica'
    FONT_NAME_BOLD = 'Helvetica-Bold'
    
    # Style sizes
    TITLE_FONT_SIZE = 18
    SUMMARY_FONT_SIZE = 12
    NOTES_FONT_SIZE = 10
    TABLE_HEADER_FONT_SIZE = 12
    TABLE_BODY_FONT_SIZE = 10
    
    # Column widths (in cm)
    COL_DAY_WIDTH = 3.0
    COL_DATE_WIDTH = 3.0
    COL_DETAILS_WIDTH = 6.5
    COL_HOURS_WIDTH = 2.5
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self.font_name = self.FONT_NAME
        self.font_name_bold = self.FONT_NAME_BOLD
    
    def generate_report(self, sessions: list, total_hours: float, week_start: datetime, 
                       vacation_days: int = 0, sick_days: int = 0, end_date: datetime = None, 
                       time_off_data: list = None, filename: str = None) -> str:
        """Generate PDF report for work sessions
        
        Args:
            sessions: List of work sessions
            total_hours: Total hours worked
            week_start: Start date of the period
            vacation_days: Number of vacation days (optional)
            sick_days: Number of sick leave days (optional)
            end_date: End date of the period (optional, defaults to week_start + 6 days)
            time_off_data: List of time off records with 'date' and 'type' fields (optional)
            filename: Custom filename for the report (optional)
        
        Returns:
            Path to the generated PDF file
        """
        if not filename:
            os.makedirs('reports', exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f'reports/work_report_{timestamp}.pdf'
        else:
            # Ensure the directory exists for custom filenames
            os.makedirs(os.path.dirname(filename) if os.path.dirname(filename) else '.', exist_ok=True)
        
        doc = SimpleDocTemplate(filename, pagesize=A4)
        elements = []
        
        # Title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Title'],
            fontName=self.font_name_bold,
            fontSize=self.TITLE_FONT_SIZE,
            spaceAfter=30,
        )
        
        # Calculate end date (default to week end if not specified)
        from datetime import timedelta
        if end_date is None:
            week_end = week_start + timedelta(days=6)
        else:
            week_end = end_date
        
        # Determine if this is a weekly or custom period report
        days_diff = (week_end - week_start).days + 1
        if days_diff == 7:
            title_text = f"Weekly Report: {week_start.strftime('%d.%m.%Y')} - {week_end.strftime('%d.%m.%Y')}"
        else:
            title_text = f"Work Report: {week_start.strftime('%d.%m.%Y')} - {week_end.strftime('%d.%m.%Y')}"
        
        elements.append(Paragraph(title_text, title_style))
        
        # Summary
        summary_style = ParagraphStyle(
            'Summary',
            parent=self.styles['Normal'],
            fontName=self.font_name,
            fontSize=self.SUMMARY_FONT_SIZE,
            spaceAfter=20,
        )
        
        hours = int(total_hours)
        minutes = int((total_hours - hours) * 60)
        summary_text = f"<b>Total Hours:</b> {hours}h {minutes}m"
        elements.append(Paragraph(summary_text, summary_style))
        
        # Add vacation/sick leave info if present
        if vacation_days > 0 or sick_days > 0:
            notes_style = ParagraphStyle(
                'Notes',
                parent=self.styles['Normal'],
                fontName=self.font_name,
                fontSize=self.NOTES_FONT_SIZE,
                textColor=colors.grey,
                spaceAfter=15,
            )
            notes_parts = []
            if vacation_days > 0:
                notes_parts.append(f"🏖 Vacation: {vacation_days} day(s)")
            if sick_days > 0:
                notes_parts.append(f"🤒 Sick Leave: {sick_days} day(s)")
            notes_text = " | ".join(notes_parts)
            elements.append(Paragraph(notes_text, notes_style))
        
        elements.append(Spacer(1, 0.5 * cm))
        
        # Prepare data by grouping by day
        from datetime import timedelta
        
        # Group sessions by date
        sessions_by_date = {}
        for s in sessions:
            if s.get('check_out'):
                date_key = s['check_in'].date()
                if date_key not in sessions_by_date:
                    sessions_by_date[date_key] = []
                sessions_by_date[date_key].append(s)
        
        # Create time off dict by date
        time_off_by_date = {}
        if time_off_data:
            for t in time_off_data:
                time_off_by_date[t['date']] = t['type']
        
        # Day names
        day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        
        # Table header
        data = [['Day', 'Date', 'Details', 'Hours']]
        
        # Iterate through each day in the period
        current_date = week_start
        while current_date.date() <= week_end.date():
            date_key = current_date.date()
            day_name = day_names[current_date.weekday()]
            date_str = current_date.strftime('%d.%m.%Y')
            
            # Check if this is a vacation or sick day
            if date_key in time_off_by_date:
                if time_off_by_date[date_key] == 'vacation':
                    data.append([day_name, date_str, 'Vacation', '4.0h'])
                elif time_off_by_date[date_key] == 'sick':
                    data.append([day_name, date_str, 'Sick Leave', '4.0h'])
            # Check if this day has work sessions
            elif date_key in sessions_by_date:
                day_sessions = sessions_by_date[date_key]
                day_total = 0
                details_parts = []
                
                for s in day_sessions:
                    try:
                        check_in_str = s['check_in'].strftime('%H:%M')
                        check_out_str = s['check_out'].strftime('%H:%M')
                        duration = (s['check_out'] - s['check_in']).total_seconds() / 3600
                        day_total += duration
                        details_parts.append(f"{check_in_str}-{check_out_str}")
                    except (KeyError, AttributeError, TypeError):
                        continue
                
                if details_parts:
                    details_text = ', '.join(details_parts)
                    hours_text = f"{day_total:.1f}h"
                    data.append([day_name, date_str, details_text, hours_text])
            else:
                # Day off
                data.append([day_name, date_str, 'Day off', '—'])
            
            current_date += timedelta(days=1)
        
        # Create table
        table = Table(data, colWidths=[
            self.COL_DAY_WIDTH * cm,
            self.COL_DATE_WIDTH * cm,
            self.COL_DETAILS_WIDTH * cm,
            self.COL_HOURS_WIDTH * cm
        ])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), self.font_name_bold),
            ('FONTSIZE', (0, 0), (-1, 0), self.TABLE_HEADER_FONT_SIZE),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('FONTNAME', (0, 1), (-1, -1), self.font_name),
            ('FONTSIZE', (0, 1), (-1, -1), self.TABLE_BODY_FONT_SIZE),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey]),
        ]))
        
        elements.append(table)
        
        # Build PDF
        doc.build(elements)
        return filename


# Global PDF generator instance
pdf_generator = PDFGenerator()
