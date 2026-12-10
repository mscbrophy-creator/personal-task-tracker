# Personal task tracker

A small Python and Streamlit app for organising personal errands, appointments, household jobs, and follow-ups.

The demo explores a practical question: how can a personal assistant keep track of what needs doing, what is overdue, and what is waiting for approval?

## Features

- Add, edit, complete, and delete tasks.
- Record categories, priorities, optional due dates, notes, and next actions.
- See open, due-today, overdue, and waiting counts.
- Inspect the matching tasks with views, search, and filters.
- Download all tasks as a CSV.
- Try six fictional errands and reset the examples.
- Explore vet records, vet bills, pet insurance claims, reimbursement follow-ups,
  gym rescheduling, and household repairs, each with a clear next action.
- Use a warm cream and sage interface with a small original SVG illustration.

## Demo behaviour

The default mode uses fictional errands. Each visitor has an independent copy in their own browser session. Changes survive app reruns but reset with a new session or server restart. This is a portfolio demonstration, not a private shared task service.

Due-date checks use Africa/Johannesburg time. Waiting tasks can also be overdue. Completed tasks are excluded from open, due-today, and overdue counts. Dates organise tasks; no reminders or calls are sent.

## Run locally on Windows

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1
```

On the original learning computer, `Start demo.cmd` also reuses the installed Python environment from the earlier proposal dashboard.

Optional local saved mode uses SQLite. See `README.txt` for instructions. It is separate from the session-based online demo and does not provide shared storage or authentication.

## Project files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit interface, forms, views, and export |
| `task_store.py` | Task rules, fictional examples, and optional local storage |
| `.streamlit/config.toml` | Colours, fonts, and spacing |
| `assets/quiet-morning.svg` | Decorative illustration |
| `requirements.txt` | Python dependencies |
| `learning_first_variables.py` | The first Python exercise |

## Publish the fictional demo

Deploy this repository through [Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), with `app.py` as the entry point. Leave `TASK_TRACKER_MODE` unset to retain demo mode. Include both the `assets` and `.streamlit` folders.

## Learning focus

Variables, lists, dictionaries, conditions, functions, form validation, filtering, session state, and local persistence. The code is divided into sections so it can be explored one concept at a time.
