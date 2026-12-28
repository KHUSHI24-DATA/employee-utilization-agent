import type { LoadState } from "./types";

export type Tone = "good" | "warn" | "bad" | "neutral" | "info";

/** Dates such as 2027-01-11 have no time zone, so read them as they are written. */
function parts(iso: string) {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
  return new Date(year, month - 1, day);
}

export const longDate = (iso: string) =>
  parts(iso).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" });

export const shortDate = (iso: string) => parts(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });

/** Story time is Central. Show the clock time exactly as recorded, whatever the viewer's time zone. */
export function storyTime(iso: string) {
  const [hour, minute] = iso.slice(11, 16).split(":").map(Number);
  return `${hour % 12 || 12}:${String(minute).padStart(2, "0")} ${hour < 12 ? "AM" : "PM"}`;
}

export const LOAD: Record<LoadState, [string, Tone]> = {
  overloaded: ["Overloaded", "bad"],
  balanced: ["Balanced", "neutral"],
  has_room: ["Has room", "info"],
};

const RESULTS: Record<string, [string, Tone]> = {
  running: ["Running", "info"],
  ok: ["Done", "good"],
  changed: ["Approved", "good"],
  submitted: ["Sent", "good"],
  solved: ["Solved", "good"],
  proposed: ["Waiting for approval", "warn"],
  not_found: ["None found", "neutral"],
  no_action: ["No change", "neutral"],
  blocked: ["Blocked", "bad"],
  error: ["No result", "warn"],
};

export const resultLabel = (status: string): [string, Tone] => RESULTS[status] ?? [status, "neutral"];
export const STATUS: Record<string, [string, Tone]> = {
  approved: ["Approved", "good"],
  dismissed: ["Dismissed", "neutral"],
  blocked: ["Stopped by a rule", "bad"],
};

export const count = (number: number, one: string, many: string) => `${number} ${number === 1 ? one : many}`;
