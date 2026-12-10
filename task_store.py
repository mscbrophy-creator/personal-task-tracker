"""Task rules and local storage, separate from the webpage code."""
from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TypedDict, cast
from uuid import uuid4
from zoneinfo import ZoneInfo

STATUSES = ["To do", "In progress", "Waiting for approval", "Waiting for someone", "Done"]
PRIORITIES = ["High", "Medium", "Low"]
CATEGORIES = ["Appointments", "Household", "Shopping", "Travel", "Personal admin", "Other"]

class Task(TypedDict):
    id: str
    title: str
    status: str
    priority: str
    category: str
    due: str
    next_action: str
    notes: str
    created: str
    updated: str
    version: int

def today() -> date:
    return datetime.now(ZoneInfo("Africa/Johannesburg")).date()

def timestamp() -> str:
    return datetime.now(ZoneInfo("Africa/Johannesburg")).isoformat(timespec="microseconds")

def make_task(title: str, status: str = "To do", priority: str = "Medium",
              category: str = "Other", due: str = "", next_action: str = "", notes: str = "") -> Task:
    title = title.strip()
    if not title:
        raise ValueError("Please enter a task name.")
    if len(title) > 160:
        raise ValueError("Keep the task name to 160 characters or fewer.")
    if status not in STATUSES or priority not in PRIORITIES or category not in CATEGORIES:
        raise ValueError("Choose a listed status, priority, and category.")
    if due:
        date.fromisoformat(due)
    now = timestamp()
    return Task(id=uuid4().hex, title=title, status=status, priority=priority,
                category=category, due=due, next_action=next_action.strip(),
                notes=notes.strip(), created=now, updated=now, version=1)

def is_overdue(task: Task, on: date) -> bool:
    return bool(task["due"] and task["status"] != "Done" and date.fromisoformat(task["due"]) < on)

def due_label(task: Task, on: date) -> str:
    if task["status"] == "Done":
        return "Completed"
    if not task["due"]:
        return "No due date"
    days = (date.fromisoformat(task["due"]) - on).days
    if days < 0:
        return f"Overdue by {-days} day(s)"
    if days == 0:
        return "Due today"
    if days == 1:
        return "Due tomorrow"
    return f"Due in {days} days"

def select_view(tasks: list[Task], view: str, on: date) -> list[Task]:
    if view == "Open":
        return [t for t in tasks if t["status"] != "Done"]
    if view == "Overdue":
        return [t for t in tasks if is_overdue(t, on)]
    if view == "Waiting":
        return [t for t in tasks if t["status"].startswith("Waiting")]
    if view == "Done":
        return [t for t in tasks if t["status"] == "Done"]
    return list(tasks)

def sort_tasks(tasks: list[Task]) -> list[Task]:
    return sorted(tasks, key=lambda t: (t["status"] == "Done", t["due"] or "9999-12-31",
                                        PRIORITIES.index(t["priority"]), t["title"].casefold(), t["id"]))

def demo_tasks(on: date) -> list[Task]:
    def day(offset: int) -> str:
        return (on + timedelta(days=offset)).isoformat()
    return [
        make_task("Book a dentist appointment", category="Appointments", priority="High",
                  due=day(0), next_action="Ask which morning works best.",
                  notes="Fictional example. Preference: a morning appointment."),
        make_task("Arrange a plumber", status="Waiting for approval", category="Household",
                  priority="High", due=day(-1), next_action="Get approval for the quote.",
                  notes="Fictional example. Two quotes have been requested."),
        make_task("Research a birthday gift", status="In progress", category="Shopping",
                  due=day(2), next_action="Shortlist three options.", notes="Fictional example."),
        make_task("Confirm airport transfer", status="Waiting for someone", category="Travel",
                  due=day(1), next_action="Follow up with the driver.", notes="Fictional example."),
        make_task("Compare home cleaning services", category="Household", priority="Low",
                  next_action="Compare availability and quotes.", notes="Fictional example."),
        make_task("Collect dry cleaning", status="Done", category="Personal admin",
                  due=day(-2), notes="Fictional example. Collected and checked."),
    ]

class LocalStore:
    """Atomic SQLite saves, with version checks to prevent overwriting stale edits."""
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
                priority TEXT NOT NULL, category TEXT NOT NULL, due TEXT NOT NULL,
                next_action TEXT NOT NULL, notes TEXT NOT NULL, created TEXT NOT NULL,
                updated TEXT NOT NULL, version INTEGER NOT NULL)""")

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def read(self) -> list[Task]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM tasks").fetchall()
        return [cast(Task, dict(row)) for row in rows]

    def save(self, task: Task, expected_version: int | None = None) -> None:
        with self.connect() as conn:
            if expected_version is None:
                conn.execute("""INSERT INTO tasks VALUES (
                    :id, :title, :status, :priority, :category, :due, :next_action,
                    :notes, :created, :updated, :version)""", task)
            else:
                result = conn.execute("""UPDATE tasks SET title=:title, status=:status,
                    priority=:priority, category=:category, due=:due, next_action=:next_action,
                    notes=:notes, updated=:updated, version=:version
                    WHERE id=:id AND version=:expected""", {**task, "expected": expected_version})
                if result.rowcount != 1:
                    raise ValueError("This task changed or was removed. Close this form, refresh, and try again.")

    def delete(self, task: Task) -> None:
        with self.connect() as conn:
            result = conn.execute("DELETE FROM tasks WHERE id=? AND version=?", (task["id"], task["version"]))
            if result.rowcount != 1:
                raise ValueError("This task changed or was removed. Refresh before deleting it.")
