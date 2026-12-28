import type { ActivityEvent, AgentEvent, DemoState, Directory, Handbook, Proposal, Snapshot, System, View } from "./types";

async function problem(response: Response): Promise<Error> {
  const body = await response.json().catch(() => null);
  const detail = body && typeof body.detail === "string" ? body.detail : null;
  return new Error(detail ?? `The server returned an error (${response.status}).`);
}

async function request<T>(path: string, body?: unknown): Promise<T> {
  const options: RequestInit | undefined =
    body === undefined
      ? undefined
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) throw await problem(response);
  return response.json() as Promise<T>;
}

const where = (view: View, scope: string) => new URLSearchParams({ view, scope }).toString();

export const api = {
  directory: () => request<Directory>("/directory"),
  snapshot: (view: View, scope: string) => request<Snapshot>(`/snapshot?${where(view, scope)}`),
  guides: (view: View) => request<Handbook>(`/guides?view=${view}`),
  activity: (view: View, scope: string) => request<ActivityEvent[]>(`/activity?${where(view, scope)}`),
  decide: (key: string, answer: "approve" | "dismiss", view: View) =>
    request<{ proposal: Proposal; stopped: string | null }>(`/changes/${key}/${answer}`, { view }),
  solveHelp: (key: string, view: View, scope: string) => request<unknown>(`/help/${key}/solve?${where(view, scope)}`, {}),
  demo: () => request<DemoState>("/demo"),
  runStep: (step: string) => request<DemoState>(`/demo/steps/${step}`, {}),
  setOutage: (system: System, down: boolean) => request<DemoState>("/demo/outages", { system, down }),
  reset: () => request<DemoState>("/demo/reset", {}),
};

/** Split a server-sent event stream into events. Network chunks can end anywhere, even inside a character. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<AgentEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        const line = block.split("\n").find((l) => l.startsWith("data: "));
        if (line) yield JSON.parse(line.slice(6)) as AgentEvent;
      }
      if (done) return;
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}

export interface Question {
  session_id: string;
  view: View;
  scope: string;
  message: string;
}

export async function* ask(question: Question, signal: AbortSignal): AsyncGenerator<AgentEvent> {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(question),
    signal,
  });
  if (!response.ok || !response.body) throw await problem(response);
  yield* readEvents(response.body);
}
