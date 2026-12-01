# Stride — Personal Running Coach

A local, mobile-first running planner and workout tracker.

## Phase 1 features
- Flask application factory and local SQLite database
- SQLAlchemy models for running profile, plans, planned workouts, and completed workouts
- Basic mobile-first dashboard
- JSON API for health status and running profile
- PWA manifest and basic service worker shell caching

## Requirements
- Python 3.10+
- A phone and computer on the same trusted Wi-Fi network if you want to test from your phone

## Setup

```bash
python -m venv .venv
```

Activate the environment:

macOS / Linux:
```bash
source .venv/bin/activate
```

Windows PowerShell:
```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies and start the app:

```bash
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:5000` on your computer.

## Open it on your phone

1. Make sure your phone and computer are on the same trusted Wi-Fi network.
2. Find your computer's local IP address.
3. On your phone, visit `http://COMPUTER-IP:5000`.

The Flask development server is for local development only. Do not expose it to the public internet. PWA installation and service-worker features generally require HTTPS or localhost; plain local-network HTTP may let you preview the site but may not enable every install/offline feature.

## Database

The database is created automatically at `instance/running.db` on first launch. Back up this file to preserve your profile and future workout data.

## Run tests

```bash
python -m unittest discover -s tests
```

## Roadmap
- Phase 2: static multi-week 5K training plan generator
- Phase 3: manual workout logging and CSV imports
- Phase 4: pace, mileage, and consistency analytics
- Phase 5: refinements, backup/export, and optional integrations
