// SPDX-License-Identifier: Apache-2.0
// Portable body of a Wellness record. Keep validation in sync with the gateway.
const PREFIX = "onemind.wellness-day/v1\n";
export const WELLNESS_NOTES_LIMIT = 60_000;
export const WELLNESS_METRICS = [
  { key: "sleep_minutes", label: "Sleep", unit: "min", min: 0, max: 1440 },
  { key: "steps", label: "Steps", unit: "", min: 0, max: 2_147_483_647 },
  { key: "heart_rate_bpm", label: "Heart rate", unit: "bpm", min: 1, max: 1000 },
] as const;
type MetricKey = (typeof WELLNESS_METRICS)[number]["key"];
export type WellnessDay = { date: string; notes?: string } & Partial<Record<MetricKey, number>>;

export function parseWellnessDay(input: unknown): WellnessDay {
  if (!input || typeof input !== "object" || Array.isArray(input)) throw new Error("Expected a daily wellness entry.");
  const fields = input as Record<string, unknown>;
  const date = fields.date;
  if (typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date) || date.startsWith("0000-")) {
    throw new Error("Date must use YYYY-MM-DD.");
  }
  const instant = new Date(`${date}T00:00:00Z`);
  if (Number.isNaN(instant.getTime()) || !instant.toISOString().startsWith(date)) {
    throw new Error("Date must be a real calendar day.");
  }
  if (Object.keys(fields).some((key) => key !== "date" && key !== "notes" && !WELLNESS_METRICS.some((metric) => metric.key === key))) {
    throw new Error("This entry contains an unknown field.");
  }
  const entry: WellnessDay = { date };
  for (const { key, label, min, max } of WELLNESS_METRICS) {
    const amount = fields[key];
    if (amount == null) continue;
    if (typeof amount !== "number" || !Number.isInteger(amount) || amount < min || amount > max) {
      throw new Error(`${label} must be a whole number between ${min} and ${max}.`);
    }
    entry[key] = amount;
  }
  if (fields.notes !== undefined) {
    if (typeof fields.notes !== "string" || [...fields.notes].length > WELLNESS_NOTES_LIMIT) {
      throw new Error(`Notes must be text up to ${WELLNESS_NOTES_LIMIT} characters.`);
    }
    if (fields.notes) entry.notes = fields.notes;
  }
  return entry;
}

export function encodeWellnessBody(entry: WellnessDay): string {
  return PREFIX + JSON.stringify(entry);
}

export function decodeWellnessBody(body = ""): { entry?: WellnessDay; notes: string } {
  if (body.startsWith(PREFIX)) {
    try {
      const entry = parseWellnessDay(JSON.parse(body.slice(PREFIX.length)));
      return { entry, notes: entry.notes ?? "" };
    } catch {
      // Keep old text bodies readable, even when they begin with the marker.
    }
  }
  return { notes: body };
}
