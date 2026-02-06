# Observations Dashboard

Next.js dashboard for managing Procore Observations.

## Setup

1. **Install dependencies:**
   ```bash
   cd observations-dashboard
   npm install
   ```

2. **Configure API URL:**
   Create a `.env.local` file (optional, defaults to `http://localhost:8082`):
   ```env
   NEXT_PUBLIC_API_BASE_URL=http://localhost:8082
   ```

3. **Start the development server:**
   ```bash
   npm run dev
   ```

4. **Start the backend API:**
   ```bash
   cd ../observations_backend
   uvicorn api.main:app --port 8082 --reload
   ```

The dashboard will be available at `http://localhost:3000`.

## Features

- View all open observations
- Filter by status
- Search by number, name, assignee, or status
- Sort by number, due date, days late, or days in court
- Add/edit notes for each observation
- Open observation links in Procore
- Email reminders (when email lookup is working)
