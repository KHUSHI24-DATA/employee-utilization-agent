export type View = "manager" | "lead" | "member";
export type System = "people" | "calendar" | "projects";

export interface DirectoryPerson {
  person_id: string;
  name: string;
  title: string;
  team: string;
  office: string;
}

export interface Directory {
  teams: string[];
  people: DirectoryPerson[];
}

export interface Task {
  task_id: string;
  name: string;
  skill: string;
  level: number;
  hours: number;
  urgent: boolean;
  fixed: boolean;
  moved: boolean;
  url: string | null;
}

export type LoadState = "overloaded" | "balanced" | "has_room";

export interface PersonRow extends DirectoryPerson {
  skills: Record<string, number>;
  planned_hours: number;
  available_hours: number;
  away_hours: number;
  percent: number;
  state: LoadState;
  hours_over: number;
  hours_free_to_limit: number;
  tasks: Task[];
}

export interface TeamRow {
  team: string;
  people: number;
  planned_hours: number;
  available_hours: number;
  percent: number;
}

export interface Leg {
  person_id: string;
  name: string;
  office: string;
  hours: number;
  starts: number;
  ends: number;
  when: string;
  handover: string;
}

export interface Handoff {
  task: string;
  skill: string;
  owner: string;
  total_hours: number;
  one_person_elapsed_hours: number;
  handoff_elapsed_hours: number;
  legs: Leg[];
}

export interface Proposal {
  key: string;
  kind: "move" | "staff" | "handoff" | "temporary_help" | "later_start";
  status: "pending" | "approved" | "dismissed" | "blocked";
  title: string;
  detail: string;
  note: string;
  score: number | null;
  url: string | null;
}

export interface Metrics {
  people: number;
  percent_used: number;
  overloaded: number;
  has_room: number;
  highest_percent: number;
  free_hours_to_limit: number;
  requests_waiting: number;
}

/** What one view may see. The server leaves out everything else. */
export interface Snapshot {
  now: string;
  problem: string | null;
  proposals: Proposal[];
  help: { key: string; status: "open" | "solved"; scope: string; raised_by: string; title: string; message: string }[];
  people?: PersonRow[];
  teams?: TeamRow[];
  requests?: Task[];
  skills?: { skill: string; needed_hours: number; available_hours: number }[];
  gaps?: { skill: string; short_hours: number; detail: string }[];
  tasks_from?: string;
  before?: Metrics;
  current?: Metrics;
  handoff?: Handoff | null;
  handoff_approved?: boolean;
  handovers?: { key: string; task: string; hours: number; when: string; handover: string; note: string }[];
}

export interface DemoState {
  now: string;
  outages: Record<System, boolean>;
  steps: { id: string; label: string; done: boolean }[];
  model: string;
}

export interface ActivityEvent {
  id: number;
  at: string;
  scope: string;
  actor: string;
  title: string;
  detail: string;
  outcome: string;
  rule: string | null;
  reference: string | null;
}

export interface Source {
  citation: string;
  verified: boolean;
  heading?: string;
  text?: string;
  owner?: string;
  version?: string;
  effective?: string;
}

export interface Guide {
  id: string;
  title: string;
  owner: string;
  version: string;
  effective: string;
  audience: string;
  sections: { section: string; heading: string; text: string }[];
}

export interface Handbook {
  guides: Guide[];
  rules: { code: string; title: string; meaning: string }[];
}

export interface NumberCheck {
  checked: number;
  unmatched: string[];
}

export type AgentEvent =
  | { type: "started" }
  | { type: "text"; step: number; text: string }
  | {
      type: "tool_started";
      id: string;
      step: number;
      name: string;
      label: string;
      system: string;
      changes: boolean;
      args: Record<string, unknown>;
    }
  | {
      type: "tool_finished";
      id: string;
      status: string;
      summary: string;
      result: Record<string, unknown>;
      milliseconds: number;
    }
  | { type: "sources"; sources: Source[] }
  | ({ type: "numbers" } & NumberCheck)
  | { type: "done"; seconds: number }
  | { type: "error"; message: string };
