import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { ActivityEvent, Directory, Snapshot, View } from "../types";

/** Loads what one view may see and keeps it current. */
export function usePlanning(view: View, scope: string) {
  const [directory, setDirectory] = useState<Directory>({ teams: [], people: [] });
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const latest = useRef(0);
  const current = useRef({ view, scope });
  current.current = { view, scope };

  const refresh = useCallback(async () => {
    const { view, scope } = current.current;
    const request = ++latest.current;
    try {
      const [next, log] = await Promise.all([
        api.snapshot(view, scope),
        view === "member" ? Promise.resolve([]) : api.activity(view, scope),
      ]);
      if (request !== latest.current) return; // a slower, older answer must not replace a newer one
      setSnapshot(next);
      setEvents(log);
      setProblem(null);
    } catch (error) {
      if (request === latest.current) setProblem(error instanceof Error ? error.message : "Something went wrong.");
    }
    // A contractor can join during the story, so read the names again too.
    void api.directory().then(setDirectory, () => undefined);
  }, []);

  useEffect(() => {
    setSnapshot(null);
    void refresh();
  }, [view, scope, refresh]);

  return { directory, snapshot, events, problem, refresh };
}
