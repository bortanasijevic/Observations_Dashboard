# Observations Dashboard Backend

Backend API for the Observations Dashboard that pulls data from Procore and serves it via FastAPI.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Ensure authentication tokens are configured (shared with other DEC dashboards).

## Running the Backend

Start the FastAPI server:

```bash
cd /Users/bortanasijevic/Projects/DEC/Observations_Dashboard/observations_backend
uvicorn api.main:app --port 8082 --reload
```

## Automatic Processes

- **Assignee Email Lookup**: Automatically builds `assignee_email_lookup.json` from Punch List data on server startup and before each refresh.
- **Observations Refresh**: Use the "Refresh Data" button in the dashboard UI, or call `POST /observations/refresh` to pull fresh data from Procore.

## Key Files

- `pull_observations.py` - Main script that fetches observations from Procore API
- `build_assignee_email_lookup.py` - Builds email lookup table from Punch List data
- `api/main.py` - FastAPI application serving observation data
- `observations.json` - Generated observation data (used by the dashboard)
- `assignee_email_lookup.json` - Generated email lookup table (used by pull_observations.py)

## API Endpoints

- `GET /health` - Health check
- `GET /observations` - Get all observations
- `POST /observations/refresh` - Refresh observations from Procore (also updates email lookup)
