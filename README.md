# Observations Dashboard

A dashboard for managing and tracking Procore observations with email reminders and notes functionality.

## Project Structure

- `observations-dashboard/` - Next.js frontend application
- `observations_backend/` - Python FastAPI backend with Procore integration

## Features

- View and filter observations from Procore
- Email reminders with assignee email resolution
- Local notes for each observation
- Automatic assignee email lookup from Punch List data
- Real-time data refresh

## Setup

### Backend

1. Install Python dependencies:
```bash
cd observations_backend
pip install -r requirements.txt
```

2. Configure authentication (uses shared tokens from other DEC dashboards)

3. Start the backend server:
```bash
uvicorn api.main:app --port 8082 --reload
```

### Frontend

1. Install Node.js dependencies:
```bash
cd observations-dashboard
npm install
```

2. Start the development server:
```bash
npm run dev
```

The dashboard will be available at `http://localhost:3001/`

## Data Refresh

- Click the "Refresh Data" button in the dashboard UI to pull fresh observations from Procore
- The system automatically builds assignee email lookup tables on startup and before each refresh

## License

Private project for DEC.
