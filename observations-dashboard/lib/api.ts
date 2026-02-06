import { ObservationsResponse, NoteResponse, NotePutResponse, RefreshResponse } from './schemas';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8082';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

export async function fetchObservations() {
  const res = await fetch(`${API_BASE}/observations`);
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to fetch observations: ${res.statusText}`);
  }
  const data = await res.json();
  return ObservationsResponse.parse(data);
}

export async function refreshObservations() {
  const res = await fetch(`${API_BASE}/observations/refresh`, {
    method: 'POST',
  });
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to refresh observations: ${res.statusText}`);
  }
  const data = await res.json();
  return RefreshResponse.parse(data);
}

// Notes API - uses local Next.js API routes
export async function fetchNote(itemId: string) {
  const res = await fetch(`/api/notes?item_id=${encodeURIComponent(itemId)}`);
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to fetch note: ${res.statusText}`);
  }
  const data = await res.json();
  return NoteResponse.parse(data);
}

export async function fetchAllNotes() {
  const res = await fetch('/api/notes');
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to fetch notes: ${res.statusText}`);
  }
  const data = await res.json();
  return data.notes as Record<string, string>;
}

export async function saveNote(itemId: string, text: string) {
  const res = await fetch('/api/notes', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ item_id: itemId, text }),
  });
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to save note: ${res.statusText}`);
  }
  const data = await res.json();
  return NotePutResponse.parse(data);
}

export async function cleanupNotes(currentItemIds: string[]) {
  const res = await fetch('/api/notes/cleanup', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ current_item_ids: currentItemIds }),
  });
  if (!res.ok) {
    throw new ApiError(res.status, `Failed to cleanup notes: ${res.statusText}`);
  }
  return res.json();
}
