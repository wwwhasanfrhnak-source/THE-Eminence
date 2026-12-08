"""منطق تقویم کارگاه برای نسخه موبایل — تقویم شمسی + رویدادها."""

from datetime import datetime
import jdatetime


def get_today_jalali():
    """تاریخ امروز شمسی."""
    today = datetime.now().date()
    return jdatetime.date.fromgregorian(date=today)


def get_month_days(jy, jm):
    """لیست روزهای ماه شمسی + روز هفته شروع."""
    if jm <= 6:
        days = 31
    elif jm <= 11:
        days = 30
    else:
        if jdatetime.date(jy, 12, 1).isleap():
            days = 30
        else:
            days = 29
    first = jdatetime.date(jy, jm, 1)
    return days, first.weekday()


def get_month_name(jm):
    """اسم ماه شمسی."""
    names = [
        "فروردین", "اردیبهشت", "خرداد",
        "تیر", "مرداد", "شهریور",
        "مهر", "آبان", "آذر",
        "دی", "بهمن", "اسفند",
    ]
    return names[jm - 1] if 1 <= jm <= 12 else ""


def get_month_events(jy, jm):
    """دریافت رویدادهای ماه، با کلید تاریخ میلادی."""
    from contextlib import closing

    import database

    days, _ = get_month_days(jy, jm)
    start = jdatetime.date(jy, jm, 1).togregorian().strftime("%Y-%m-%d")
    end = jdatetime.date(jy, jm, days).togregorian().strftime("%Y-%m-%d")
    events = {}

    with closing(database.get_connection()) as connection:
        queries = (
            (
                "SELECT report_date AS event_date, title AS event_title "
                "FROM reports WHERE report_date BETWEEN ? AND ?",
                ("گزارش", "#7c3aed"),
            ),
            (
                "SELECT due_date AS event_date, title AS event_title "
                "FROM tasks WHERE due_date BETWEEN ? AND ?",
                ("تسک", "#f59e0b"),
            ),
            (
                "SELECT issue_date AS event_date, "
                "number || ' — ' || printf('%,.0f', total) AS event_title "
                "FROM invoices WHERE issue_date BETWEEN ? AND ?",
                ("فاکتور", "#10b981"),
            ),
            (
                "SELECT expense_date AS event_date, "
                "title || ' — ' || printf('%,.0f', amount) AS event_title "
                "FROM expenses WHERE expense_date BETWEEN ? AND ?",
                ("هزینه", "#ef4444"),
            ),
            (
                "SELECT work_date AS event_date, "
                "username || ' — ' || printf('%.1f', hours) || 'س' AS event_title "
                "FROM timesheets WHERE work_date BETWEEN ? AND ?",
                ("ساعت کار", "#06b6d4"),
            ),
        )
        for query, (event_type, color) in queries:
            for row in connection.execute(query, (start, end)).fetchall():
                event_date = row["event_date"]
                if event_date:
                    events.setdefault(event_date, []).append(
                        (event_type, row["event_title"], color)
                    )

    return {date: events[date] for date in sorted(events)}
