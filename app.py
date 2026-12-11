"""A personal task tracker. Run with: python -m streamlit run app.py

Default: fictional demo with independent data per browser session.
Set TASK_TRACKER_MODE=local to save tasks on this computer.
"""
from __future__ import annotations

import csv
import io
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

from task_store import (
    CATEGORIES, DECISION_VIEW, PRIORITIES, STATUSES, LocalStore, Task, demo_tasks, due_label,
    make_task, select_view, sort_tasks, timestamp, today, weekly_update,
)

# 1. Settings and data. We will revisit these sections in our Python lessons.
st.set_page_config(page_title="Personal task tracker", page_icon=":material/checklist:", layout="wide")
DEMO = os.environ.get("TASK_TRACKER_MODE", "demo").lower() != "local"
APP_DIR = Path(__file__).resolve().parent
local_store: LocalStore | None = None
if DEMO:
    if "demo_tasks" not in st.session_state:
        st.session_state.demo_tasks = demo_tasks(today())
else:
    try:
        data_dir = Path(os.environ.get("TASK_TRACKER_DATA_DIR", str(APP_DIR / "data")))
        local_store = LocalStore(data_dir / "tasks.sqlite3")
    except (OSError, sqlite3.Error):
        st.error("Saved tasks could not be opened. Check that the data folder is accessible.")
        st.stop()


def load_tasks() -> list[Task]:
    if DEMO:
        return list(st.session_state.demo_tasks)
    assert local_store is not None
    return local_store.read()


def save_task(task: Task, previous: Task | None = None) -> None:
    if task["status"] != "Done":
        task["completed_on"] = ""
    elif previous and previous["status"] == "Done":
        task["completed_on"] = previous.get("completed_on", "")
    else:
        task["completed_on"] = today().isoformat()
    if DEMO:
        records = load_tasks()
        if previous is None:
            records.append(task)
        else:
            current = next((t for t in records if t["id"] == previous["id"]), None)
            if current is None or current["version"] != previous["version"]:
                raise ValueError("This task changed. Close this form and try again.")
            records = [task if t["id"] == task["id"] else t for t in records]
        st.session_state.demo_tasks = records
    else:
        assert local_store is not None
        local_store.save(task, previous["version"] if previous else None)


def delete_task(task: Task) -> None:
    if DEMO:
        st.session_state.demo_tasks = [t for t in load_tasks() if t["id"] != task["id"]]
    else:
        assert local_store is not None
        local_store.delete(task)


def finish(message: str) -> None:
    st.session_state.notice = message
    st.rerun()


# 2. Forms gather the information needed to create or update one task.
@st.dialog("Task details", width="large")
def task_form(existing: Task | None = None) -> None:
    st.caption("Update the task and its next action." if existing else "Capture an errand and what needs to happen next.")
    with st.form("task_form", border=False):
        title = st.text_input("Task name", value=existing["title"] if existing else "",
                              max_chars=160, key="task_title", placeholder="For example, arrange a plumber")
        a, b = st.columns(2)
        status = a.selectbox("Status", STATUSES,
                             index=STATUSES.index(existing["status"]) if existing else 0, key="task_status")
        priority = b.selectbox("Priority", PRIORITIES,
                               index=PRIORITIES.index(existing["priority"]) if existing else 1, key="task_priority")
        a, b = st.columns(2)
        category = a.selectbox("Category", CATEGORIES,
                               index=CATEGORIES.index(existing["category"]) if existing else 0, key="task_category")
        a, b = st.columns(2)
        due = a.date_input("Due date (optional)",
                           value=date.fromisoformat(existing["due"]) if existing and existing["due"] else None,
                           format="YYYY-MM-DD", key="task_due")
        follow_up = b.date_input("Follow-up date (optional)",
                                 value=date.fromisoformat(existing["follow_up"])
                                 if existing and existing.get("follow_up") else None,
                                 format="YYYY-MM-DD", key="task_follow_up",
                                 help="When to check back with someone about this task.")
        next_action = st.text_input("Next action or approval needed",
                                    value=existing["next_action"] if existing else "",
                                    max_chars=300, key="task_next")
        notes = st.text_area("Notes and preferences", value=existing["notes"] if existing else "",
                             max_chars=4000, key="task_notes")
        submitted = st.form_submit_button("Save task", type="primary", key="save_task")
    if submitted:
        try:
            task = make_task(title, status, priority, category, due.isoformat() if due else "", next_action, notes,
                             follow_up=follow_up.isoformat() if follow_up else "")
            if existing:
                task.update(id=existing["id"], created=existing["created"], version=existing["version"] + 1)
            save_task(task, existing)
        except (ValueError, OSError, sqlite3.Error) as error:
            st.error(str(error) if isinstance(error, ValueError) else "The task could not be saved. Please try again.")
        else:
            finish("Task updated." if existing else "Task added.")


@st.dialog("Import example email", width="large")
def import_example_email(received: date) -> None:
    invoice_id = "DEMO-1042"
    source_id = "demo-email-vet-1042"
    due = received + timedelta(days=7)
    sender = "Birch Lane Vet <billing@birchlane.example>"
    subject = f"Invoice {invoice_id} for Milo’s visit"
    body = (f"Attached is Milo’s itemised invoice for $84.00, payable by {due:%d %b %Y}. "
            "Please include the invoice number if you submit a pet insurance claim.")
    st.caption("Fictional household inbox")
    st.text(f"From: {sender}\nSubject: {subject}\n\n{body}")
    already_saved = next((t for t in load_tasks() if t["id"] == source_id), None)
    if already_saved:
        st.info(f"Already imported as “{already_saved['title']}”.")
        return
    with st.form("invoice_review", border=False):
        st.subheader("Review draft task", anchor=False)
        title = st.text_input("Task name", value=f"Review Milo’s vet invoice {invoice_id}", max_chars=160)
        action = st.text_input("Next action", value="Check the $84.00 invoice against the claim requirements.")
        left, right = st.columns(2)
        deadline = left.date_input("Invoice due date", value=due, key="invoice_due")
        follow_up = right.date_input("Follow-up date", value=received, key="invoice_follow")
        save = st.form_submit_button("Save as task", type="primary", key="invoice_save")
    if save:
        try:
            task = make_task(title, category="Bills and records", due=deadline.isoformat() if deadline else "",
                             follow_up=follow_up.isoformat() if follow_up else "", next_action=action,
                             notes=f"Fictional email from {sender}\n{subject}\n{body}")
        except ValueError as error:
            st.error(str(error))
            return
        task["id"] = source_id
        save_task(task)
        finish(f"Invoice {invoice_id} saved as a task.")


@st.dialog("Delete task")
def confirm_delete(task: Task) -> None:
    st.text(task["title"])
    st.caption("This removes the task permanently. To keep its history, mark it Done instead.")
    with st.form("delete_form", border=False):
        confirmed = st.checkbox("Yes, delete this task", key="delete_confirm")
        submitted = st.form_submit_button("Delete permanently", key="delete_submit")
    if submitted:
        if not confirmed:
            st.error("Tick the confirmation box to delete this task.")
        else:
            try:
                delete_task(task)
            except (ValueError, OSError, sqlite3.Error) as error:
                st.error(str(error) if isinstance(error, ValueError) else "The task could not be deleted.")
            else:
                finish("Task deleted.")


def export_csv(records: list[Task]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(Task.__annotations__))
    writer.writeheader()
    for record in records:
        # Keep user-entered text as text when opening the CSV in Excel.
        safe = {k: ("'" + str(v) if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v)
                for k, v in record.items()}
        writer.writerow(safe)
    return output.getvalue()


# 3. Counts and filters show the tasks that need attention.
on = today()
intro, illustration = st.columns([3, 1], vertical_alignment="center")
with intro:
    st.caption("HOME & EVERYDAY")
    st.title("A little more organised", anchor=False)
    st.markdown("A calm place for the little things that keep life moving.")
    st.caption(f"{on:%A, %d %B %Y}. Errands, appointments, and follow-ups, all together.")
    with st.container(horizontal=True):
        if st.button("Add task", icon=":material/add:", type="primary", key="add_task"):
            task_form()
        if DEMO and st.button("Import example email", icon=":material/mail:", key="import_email"):
            import_example_email(on)
with illustration:
    st.image(str(APP_DIR / "assets" / "quiet-morning.svg"), width=280, alt="")

if DEMO:
    st.caption("Practice a little: these errands are fictional, and this copy is just for you. A new session starts fresh.")
if "notice" in st.session_state:
    st.success(st.session_state.pop("notice"))

try:
    tasks = load_tasks()
except (OSError, sqlite3.Error):
    st.error("Tasks could not be read. Your saved file has not been changed. Please restart the app.")
    st.stop()

views = ["All", "Open", "Follow-ups due", DECISION_VIEW, "Overdue", "Waiting", "Done"]
counts = {view: len(select_view(tasks, view, on)) for view in views}
with st.grid(4, min_column_width=150):
    st.metric("Open tasks", counts["Open"], border=True, help="Every task that is not Done.")
    st.metric("Due today", sum(t["due"] == on.isoformat() and t["status"] != "Done" for t in tasks), border=True)
    st.metric("Overdue", counts["Overdue"], border=True, help="Due before today and not Done.")
    st.metric("Waiting", counts["Waiting"], border=True, help="Waiting for approval or waiting for someone.")
st.caption(f"{len(tasks)} tasks in total. {counts['Done']} completed. Counts cover all tasks; views below show the matching records.")

with st.sidebar:
    st.header("Make room for your day", anchor=False)
    st.caption("Find an errand, check what's waiting, or plan a little ahead.")
    search = st.text_input("Search tasks and notes", key="search", placeholder="Search by a word or phrase")
    categories = st.multiselect("Categories", CATEGORIES, key="categories")
    priorities = st.multiselect("Priorities", PRIORITIES, key="priorities")
    due_filter = st.selectbox("Due date", ["Any date", "Today", "Next 7 days", "No due date"], key="due_filter")
    st.caption("Empty category and priority filters include everything.")
    st.caption("Demo mode" if DEMO else "Saved locally on this computer")
    if DEMO and st.button("Reset fictional examples", key="reset_demo", icon=":material/restart_alt:"):
        st.session_state.demo_tasks = demo_tasks(on)
        for key in ("search", "categories", "priorities", "due_filter", "view", "selected_task"):
            st.session_state.pop(key, None)
        finish("Fictional examples restored.")

view = st.segmented_control("Show tasks", views, default="All", required=True, key="view",
                            format_func=lambda value: f"{value} ({counts[value]})")
visible = select_view(tasks, view or "All", on)
term = search.strip().casefold()
visible = [t for t in visible
           if (not term or term in " ".join([t["title"], t["notes"], t["next_action"]]).casefold())
           and (not categories or t["category"] in categories)
           and (not priorities or t["priority"] in priorities)]
if due_filter == "Today":
    visible = [t for t in visible if t["due"] == on.isoformat()]
elif due_filter == "Next 7 days":
    visible = [t for t in visible if t["due"] and 0 <= (date.fromisoformat(t["due"]) - on).days <= 6]
elif due_filter == "No due date":
    visible = [t for t in visible if not t["due"]]
visible = sort_tasks(visible)

if view == DECISION_VIEW:
    if not visible:
        st.info("No decisions match these filters." if counts[DECISION_VIEW] else "You’re all caught up. No decisions are waiting.")
    for pending in visible:
        with st.container(border=True):
            st.subheader(pending["title"], anchor=False)
            st.text(pending["next_action"] or "What would you like Charlene to do next?")
            if pending["notes"]:
                st.text(pending["notes"])
            with st.form(f"decision_{pending['id']}", border=False):
                reply = st.text_input("Your decision", placeholder="For example, please book the 9 am session.",
                                      max_chars=250, key=f"reply_{pending['id']}")
                submit = st.form_submit_button("Save decision", key=f"resolve_{pending['id']}")
            if submit:
                if not reply.strip():
                    st.error("Enter your choice or the change you would like.")
                else:
                    updated = pending.copy()
                    updated.update(status="In progress", next_action=reply.strip(),
                                   notes=(pending["notes"] + "\n\nDecision on " + on.isoformat() + ": " + reply.strip()).strip(),
                                   updated=timestamp(), version=pending["version"] + 1)
                    try:
                        save_task(updated, pending)
                    except (ValueError, OSError, sqlite3.Error) as error:
                        st.error(str(error) if isinstance(error, ValueError) else "The decision could not be saved. Try again.")
                    else:
                        finish("Decision saved. The task is now in progress.")
else:
    with st.container(border=True):
        st.subheader("Little things to take care of", anchor=False)
        st.caption(f"Showing {len(visible)} of {len(tasks)} tasks. Sorted by unfinished first, due date, then priority.")
        if visible:
            rows = [{"Task": t["title"], "Status": t["status"], "Priority": t["priority"],
                     "Category": t["category"], "Follow-up date": t.get("follow_up") or "Not set",
                     "Due date": t["due"] or "Not set",
                     "Timing": due_label(t, on), "Next action": t["next_action"]} for t in visible]
            st.dataframe(rows, hide_index=True, alt="Tasks matching the selected view and filters, with due dates and next actions.")
        elif tasks:
            st.info("No tasks match this view. Choose All or adjust the filters.")
        else:
            st.info("Your list is empty. Use Add task to capture your first errand.")

# 4. Select a task to see its notes, change its details, or complete it.
if visible and view != DECISION_VIEW:
    st.subheader("Review or update a task", anchor=False)
    lookup = {t["id"]: t for t in visible}
    selected = st.selectbox("Choose a task", list(lookup), index=None, key="selected_task",
                            placeholder="Select a task to see its details",
                            format_func=lambda task_id: f"{lookup[task_id]['title']} ({task_id[:6]})")
    if selected:
        task = lookup[selected]
        with st.container(border=True):
            st.subheader(task["title"], anchor=False)
            st.text(f"{task['status']} | {task['priority']} priority | {task['category']} | {due_label(task, on)}")
            if task.get("follow_up"):
                st.text(f"Follow-up date: {task['follow_up']}")
            if task["next_action"]:
                st.markdown("**Next action**")
                st.text(task["next_action"])
            if task["notes"]:
                st.markdown("**Notes and preferences**")
                st.text(task["notes"])
            with st.container(horizontal=True):
                if st.button("Edit task", icon=":material/edit:", key="edit_task"):
                    task_form(task)
                if st.button("Mark done", icon=":material/check:", key="mark_done", disabled=task["status"] == "Done"):
                    updated = task.copy()
                    updated.update(status="Done", updated=timestamp(), version=task["version"] + 1)
                    try:
                        save_task(updated, task)
                    except (ValueError, OSError, sqlite3.Error) as error:
                        st.error(str(error) if isinstance(error, ValueError) else "The update could not be saved.")
                    else:
                        finish("Task marked Done.")
                if st.button("Delete task", icon=":material/delete:", key="delete_task"):
                    confirm_delete(task)

with st.container(horizontal=True):
    st.download_button("Download all tasks as CSV", data=export_csv(tasks).encode("utf-8-sig"),
                       file_name=f"personal-tasks-{on.isoformat()}.csv", mime="text/csv",
                       icon=":material/download:", key="download_tasks", on_click="ignore")
    if st.button("Refresh list", icon=":material/refresh:", key="refresh"):
        st.rerun()

with st.expander("Weekly update draft"):
    st.caption("Review the past seven days and copy the message for Anne. Includes tasks across all views.")
    st.code(weekly_update(tasks, on), language=None, wrap_lines=True)

with st.expander("How to use this tracker"):
    st.markdown("""1. **Add task**: enter the errand, status, priority, and an optional due date.
2. **Next action**: say what you need to do, or whose approval you need.
3. **Needs Anne’s decision**: set a task to Waiting for approval, put the question in Next action, and add options or a recommendation in Notes.
4. **Review or update**: choose a task, then edit it or mark it Done.
5. **Download**: export all tasks, even when the list is filtered.

Follow-ups due shows open tasks scheduled for a check-in today or earlier. Move the follow-up
date after a check-in, or clear it when no further follow-up is needed.
Waiting tasks may also be overdue. A task due today becomes overdue tomorrow unless it is Done.
Next 7 days includes today and the following six days. Due dates organise the list; they do not send reminders.
""")
    st.caption("This demo shows a possible way of working. The fictional errands can be adapted after you agree on responsibilities.")
    st.caption("Due-date checks use Africa/Johannesburg time. We can adapt this for your preferred time zone.")
