# Tasks Monitor

A local, read-only dashboard for the tasks directly inside Windows Task Scheduler’s `\Mine\` folder. Task Scheduler remains the scheduler. This app never starts, stops, enables, disables, or edits tasks or scripts.

Dark mode is the default, with a compact task table and a Task Scheduler inspired favicon. The app uses Python's standard library, plain HTML/CSS/JavaScript, and Windows PowerShell; there are no packages to install.

## Requirements

- Windows with Windows PowerShell and Task Scheduler.
- Python 3.10 or newer, including `pythonw.exe`, with `python` available on PATH.
- Tasks in the `\Mine\` folder, readable by the account running the dashboard.

## Get the code

```powershell
git clone https://github.com/rufusmccoot/work-TasksMonitor.git
cd work-TasksMonitor
```

## Start

Double-click **Start-Dashboard.cmd**, or run:

```powershell
.\Start-Dashboard.ps1
```

Open <http://127.0.0.1:8765>. The launcher starts Python without a console and exits; the dashboard keeps running in the background. Closing the browser does not stop it. Double-click **Stop-Dashboard.cmd** to stop this workspace's dashboard. Startup errors and HTTP logs go to `dashboard.stderr.log`; console output goes to `dashboard.stdout.log`.

It requires Windows PowerShell (included with Windows) and Python 3.10 or newer, including `pythonw.exe`. No packages or online assets are needed. Use your usual Windows account. If Windows denies access to Scheduler, launch as administrator.

To use another port or skip opening the browser:

```powershell
.\Start-Dashboard.ps1 -Port 8766 -NoBrowser
.\Stop-Dashboard.ps1 -Port 8766
```

For a visible console while troubleshooting, use `Start-Dashboard.ps1 -Foreground`; press Ctrl+C to stop that instance.

## Start automatically with Task Scheduler

To keep Task Scheduler's process tracking, End command, and failure restart settings effective, launch Python directly rather than the detached launcher:

- Program: `C:\Program Files\Python314\pythonw.exe`
- Arguments: `"C:\git\work-TasksMonitor\server.py" --port 8765`
- Start in: `C:\git\work-TasksMonitor`

Use your own Python installation path if different. `pythonw.exe` serves the dashboard without a persistent console window. Do not add `--open-browser` unless you want a browser opened at each start. If failure restart is enabled, use Task Scheduler to disable/end the task when intentionally stopping it. The stop shortcut does not change Task Scheduler settings.

Suggested task settings:

- Trigger: **At log on**, for your account (optional 30-second delay).
- Restart on failure: every **1 minute**, up to **3 attempts**.
- If already running: **Do not start a new instance**.
- Clear **Stop the task if it runs longer than** in both the trigger and task settings.
- If needed on a laptop, clear the conditions that prevent starting or stop the task on battery power.

For availability before sign-in or after sign-out, use **At startup** and **Run whether user is logged on or not** under an account that can read the tasks. The computer must be awake for the dashboard to respond.

## Features

- Live inventory from the exact `\Mine\` folder, refreshed every 30 seconds (20-second backend cache).
- Status totals, search, status filters, name/next-run sorting, upcoming runs.
- Details with exact registered actions, schedules, account, settings, and inspected script paths.
- Bounded previews of explicitly listed local logs, with sensitive lines omitted.
- Windows event history for the selected task, if already enabled and accessible. No history settings are changed.
- Explicit connection errors and stale-data warnings. Live mode never silently uses saved inspection data.

The dashboard binds only to `127.0.0.1`, rejects foreign Host headers, uses no third-party web resources, and has no mutation endpoints. The application serves only its allowlisted static assets; it does not expose scripts, configuration files, or arbitrary file paths. Local log previews can still contain internal business information. Do not publish this service or forward its port.

## Interpretation

“Completed” means Scheduler reported exit code zero. It does not prove an import, upload, email, or report succeeded. Some scripts intentionally skip work, wait for a pipeline, or leave their window open. Review the task-specific notes and timestamps in its logs. Running/disabled state is shown separately from the previous execution result.

Log previews read only known local paths (current-month logs where applicable), up to 32 KB / 120 lines per file. Network report paths, credentials files, license files, and portal profiles are not scanned. Windows task history shows up to 40 events in the last 30 days.

## Task profiles and local evidence

Tasks added directly to Mine appear automatically. The `PROFILES` mapping in `server.py` adds descriptions, inspected script paths, and explicitly allowed local logs for known automations. These profiles currently contain machine-specific paths and workflow names; update them for another computer. Profiles are optional: an unrecognized task still appears with its live Scheduler details.

Local inspection files (`inspection-tasks.json` and `INSPECTION.md`) and runtime logs are excluded from Git. They are not required to run the live dashboard. Do not commit credentials or raw task exports that may contain sensitive action arguments.

If you have a local inspection snapshot, you can explicitly preview it offline (clearly labeled in the page):

```powershell
python server.py --snapshot inspection-tasks.json --port 8766
```

## Verify

```powershell
python -m unittest -v
node --check static/app.js
```

Tests use synthetic task definitions and do not require your local inspection export or Windows task access. They cover calendar interpretation, return codes, stale-data handling, credential-line filtering, and HTTP scope restrictions. Node is only needed for the optional JavaScript syntax check.

## Publish this checkout to the empty GitHub repository

From `C:\git\work-TasksMonitor`, after reviewing `git status`:

```powershell
git add .
git diff --cached --stat
git commit -m "Initial Tasks Monitor dashboard"
git branch -M main
git remote add origin https://github.com/rufusmccoot/work-TasksMonitor.git
git push -u origin main
```

Git may prompt you to sign in to GitHub. If `origin` already exists, check `git remote -v` and use `git remote set-url origin https://github.com/rufusmccoot/work-TasksMonitor.git` instead of `git remote add`.

## Files

| File | Purpose |
| --- | --- |
| `server.py` | Local HTTP server, task normalization, profiles, and log previews |
| `scheduler.ps1` | Reads tasks directly in `\Mine\` |
| `history.ps1` | Reads existing Windows history for a selected task |
| `static/` | Dashboard page, styles, JavaScript, and favicon |
| `Start-Dashboard.*` / `Stop-Dashboard.*` | Background start and stop shortcuts |
| `test_server.py` | Automated checks with synthetic task data |
