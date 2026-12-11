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
CATEGORIES = ["Pet care", "Pet insurance", "Bills and records", "Appointments",
              "Household", "Shopping", "Travel", "Personal admin", "Other"]
DECISION_VIEW = "Needs Anne’s decision"

class Task(TypedDict):
    id: str
    title: str
    status: str
    priority: str
    category: str
    due: str
    follow_up: str
    completed_on: str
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
              category: str = "Other", due: str = "", next_action: str = "", notes: str = "",
              *, follow_up: str = "") -> Task:
    title = title.strip()
    if not title:
        raise ValueError("Please enter a task name.")
    if len(title) > 160:
        raise ValueError("Keep the task name to 160 characters or fewer.")
    if status not in STATUSES or priority not in PRIORITIES or category not in CATEGORIES:
        raise ValueError("Choose a listed status, priority, and category.")
    if due:
        date.fromisoformat(due)
    if follow_up:
        date.fromisoformat(follow_up)
    now = timestamp()
    return Task(id=uuid4().hex, title=title, status=status, priority=priority,
                category=category, due=due, follow_up=follow_up, next_action=next_action.strip(),
                completed_on=now[:10] if status == "Done" else "",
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
    if view == DECISION_VIEW:
        return [t for t in tasks if t["status"] == "Waiting for approval"]
    if view == "Follow-ups due":
        return [t for t in tasks if t["status"] != "Done" and t.get("follow_up")
                and date.fromisoformat(t["follow_up"]) <= on]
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

def weekly_update(tasks: list[Task], on: date) -> str:
    start = on - timedelta(days=6)
    completed = [task for task in tasks if task["status"] == "Done"
                 and start.isoformat() <= task.get("completed_on", "") <= on.isoformat()]
    outstanding = []
    decisions = []
    for task in sort_tasks(select_view(tasks, "Open", on)):
        if task["status"] == "Waiting for approval":
            question = task["next_action"].strip()
            decisions.append(f"{task['title']} — {question}" if question else task["title"])
        else:
            text = task["title"]
            if task.get("follow_up"):
                text += f" (follow up {task['follow_up']})"
            outstanding.append(text)
    return "\n".join([
        f"hi anne, here’s my weekly update for {start:%d %b} to {on:%d %b %Y}.",
        "",
        "completed this week: " + ("; ".join(t["title"] for t in completed) or "none recorded."),
        "still open: " + ("; ".join(outstanding) or "none."),
        "needs your decision: " + ("; ".join(decisions) or "nothing at the moment."),
    ])

def demo_tasks(on: date) -> list[Task]:
    def day(offset: int) -> str:
        return (on + timedelta(days=offset)).isoformat()
    return [
        make_task("Request vet records", category="Pet care", priority="High", due=day(0),
                  next_action="Request the itemised invoice and visit records from the vet.",
                  notes="Fictional example. Use the owner's authorised contact process. "
                        "Check that the records cover the visit needed for the insurance claim."),
        make_task("Follow up on pet insurance reimbursement", status="Waiting for someone",
                  category="Pet insurance", priority="High", due=day(-1),
                  next_action="Ask the insurer for the claim status and expected reimbursement date.",
                  notes="Fictional example. Claim reference: DEMO-001. "
                        "Log the response and the next follow-up date. Escalate a missing document or decision."),
        make_task("Prepare pet insurance claim", status="In progress", category="Pet insurance",
                  due=day(3), follow_up=day(0), next_action="Check with the vet for the itemised invoice.",
                  notes="Fictional example. Once documents are complete and submission is authorised, "
                        "submit the claim and keep its reference. Then create a reimbursement follow-up task."),
        make_task("Reschedule personal training sessions", status="Waiting for approval",
                  category="Appointments", due=day(1),
                  next_action="Which Friday training session should I ask the gym to book?",
                  notes="The gym offered 9 am or 11 am Pacific time, with no fee for either change. "
                        "I recommend 9 am so your afternoon stays free."),
        make_task("Arrange a household repair", category="Household", priority="High",
                  next_action="Compare provider availability and request a written quote.",
                  notes="Fictional example. Agree a spending limit before booking. "
                        "Ask for approval if the quote exceeds that limit."),
        make_task("Reconcile a vet bill", status="Done", category="Bills and records",
                  due=day(-2), notes="Fictional example only. Invoice matched to the receipt and filed. "
                                    "No real bill was paid and no real claim was submitted."),
    ]

class LocalStore:
    """Atomic SQLite saves, with version checks to prevent overwriting stale edits."""
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
                priority TEXT NOT NULL, category TEXT NOT NULL, due TEXT NOT NULL,
                next_action TEXT NOT NULL, notes TEXT NOT NULL, created TEXT NOT NULL,
                updated TEXT NOT NULL, version INTEGER NOT NULL, follow_up TEXT NOT NULL DEFAULT '')""")
            if "follow_up" not in {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}:
                conn.execute("ALTER TABLE tasks ADD COLUMN follow_up TEXT NOT NULL DEFAULT ''")
            if "completed_on" not in {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}:
                conn.execute("ALTER TABLE tasks ADD COLUMN completed_on TEXT NOT NULL DEFAULT ''")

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
                conn.execute("""INSERT INTO tasks (id, title, status, priority, category, due, next_action,
                    notes, created, updated, version, follow_up, completed_on) VALUES (
                    :id, :title, :status, :priority, :category, :due, :next_action,
                    :notes, :created, :updated, :version, :follow_up, :completed_on)""", task)
            else:
                result = conn.execute("""UPDATE tasks SET title=:title, status=:status,
                    priority=:priority, category=:category, due=:due, next_action=:next_action,
                    notes=:notes, updated=:updated, version=:version, follow_up=:follow_up, completed_on=:completed_on
                    WHERE id=:id AND version=:expected""", {**task, "expected": expected_version})
                if result.rowcount != 1:
                    raise ValueError("This task changed or was removed. Close this form, refresh, and try again.")

    def delete(self, task: Task) -> None:
        with self.connect() as conn:
            result = conn.execute("DELETE FROM tasks WHERE id=? AND version=?", (task["id"], task["version"]))
            if result.rowcount != 1:
                raise ValueError("This task changed or was removed. Refresh before deleting it.")
