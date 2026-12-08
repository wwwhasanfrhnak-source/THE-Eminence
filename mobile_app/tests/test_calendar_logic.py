import importlib.util
import sys
from contextlib import closing
from pathlib import Path


MOBILE_APP_DIR = Path(__file__).resolve().parents[1]
if str(MOBILE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(MOBILE_APP_DIR))
import database
from core.calendar_logic import get_month_events


def test_month_events_include_windows_calendar_sources(tmp_path, monkeypatch):
    database_path = tmp_path / "electrocalc.db"
    monkeypatch.setattr(database, "get_database_path", lambda: database_path)
    database.initialize_database()

    project_id = database.create_project("Calendar project")
    event_date = "2024-03-20"
    report_id = database.create_report(
        project_id, "worker", "Daily report", report_date=event_date
    )
    task_id = database.create_task(
        project_id,
        "Install equipment",
        due_date=event_date,
        created_by="worker",
    )
    database.create_timesheet(
        "worker", work_date=event_date, hours=4, project_id=project_id
    )
    with closing(database.get_connection()) as connection:
        connection.execute(
            "INSERT INTO invoices (number, issue_date, total) VALUES (?, ?, ?)",
            ("INV-CAL", event_date, 1250),
        )
        connection.execute(
            "INSERT INTO expenses "
            "(project_id, title, amount, expense_date, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (project_id, "Cable", 500, event_date, event_date),
        )
        connection.commit()

    events = get_month_events(1403, 1)

    assert {event[0] for event in events[event_date]} == {
        "گزارش",
        "تسک",
        "فاکتور",
        "هزینه",
        "ساعت کار",
    }
    assert report_id and task_id
    assert event_date not in get_month_events(1403, 2)
