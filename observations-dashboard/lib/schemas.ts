import { z } from "zod";

export const ObservationRow = z.object({
  id: z.string(),
  number: z.string(),
  name: z.string(),
  status: z.string(),
  assignee: z.string(),
  due_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(), // YYYY-MM-DD (optional)
  days_late: z.number(),
  days_in_court: z.number(),
  link: z.string().url(),
  mailto_reminder: z.string().url().optional(),
});

export const ObservationsResponse = z.object({
  rows: z.array(ObservationRow),
  lastUpdated: z.string().optional(),
});

export type TObservationRow = z.infer<typeof ObservationRow>;

export const NoteResponse = z.object({
  item_id: z.string(),
  text: z.string(),
});

export const NotePutResponse = z.object({
  ok: z.boolean(),
  item_id: z.string(),
  updated_at: z.string().optional(),
});

export const RefreshResponse = z.object({
  ok: z.boolean(),
  refreshedAt: z.string().optional(),
});
