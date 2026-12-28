import { useState } from "react";
import { api } from "../api";
import { STATUS } from "../format";
import type { Proposal } from "../types";
import { JiraLink } from "./JiraLink";
import { Badge, Button, Card, Notice } from "./ui";

interface Props {
  proposals: Proposal[];
  canDecide: boolean;
  onDecided: () => Promise<void> | void;
}

/** The only place where work can move. The assistant has no tool that presses these buttons. */
export function Approvals({ proposals, canDecide, onDecided }: Props) {
  const [working, setWorking] = useState(false);
  const [stopped, setStopped] = useState<string | null>(null);
  const waiting = proposals.filter((p) => p.status === "pending");
  const decided = proposals.filter((p) => p.status !== "pending").reverse();

  const decide = async (keys: string[], answer: "approve" | "dismiss") => {
    setWorking(true);
    setStopped(null);
    try {
      for (const key of keys) {
        const result = await api.decide(key, answer, "manager");
        if (result.stopped) setStopped(`${key} was not applied. ${result.stopped}`);
      }
    } catch (error) {
      setStopped(error instanceof Error ? error.message : "Something went wrong.");
    } finally {
      await onDecided();
      setWorking(false);
    }
  };

  return (
    <Card
      title={!canDecide ? "Changes for your team" : waiting.length || !decided.length ? "Waiting for your approval" : "Changes this week"}
      aside={
        canDecide &&
        waiting.length > 1 && (
          <Button variant="primary" className="shrink-0 whitespace-nowrap" disabled={working} onClick={() => void decide(waiting.map((p) => p.key), "approve")}>
            {working ? "Updating..." : `Approve all ${waiting.length}`}
          </Button>
        )
      }
    >
      <div className="space-y-3">
        {stopped && <Notice tone="bad">{stopped}</Notice>}
        {!proposals.length && <p className="text-sm text-muted">No changes yet. Ask the assistant for a plan.</p>}
        {waiting.map((p) => (
          <article key={p.key} className="rounded-md border border-line px-3 py-2.5 text-sm">
            <h3 className="font-medium text-navy">{p.title}</h3>
            <p className="mt-0.5 text-muted">
              {p.detail}
              <JiraLink url={p.url} />
            </p>
            {p.note && (
              <details className="mt-1">
                <summary className="cursor-pointer text-info">{p.kind === "handoff" ? "Handover note" : "Message"}</summary>
                <p className="mt-1 whitespace-pre-line text-muted">{p.note}</p>
              </details>
            )}
            <div className="mt-2 flex items-center gap-2">
              {canDecide ? (
                <>
                  <Button variant="primary" disabled={working} aria-label={`Approve ${p.title}`} onClick={() => void decide([p.key], "approve")}>
                    Approve
                  </Button>
                  <Button disabled={working} aria-label={`Dismiss ${p.title}`} onClick={() => void decide([p.key], "dismiss")}>
                    Dismiss
                  </Button>
                </>
              ) : (
                <Badge tone="warn">Waiting for approval</Badge>
              )}
              <span className="ml-auto text-[13px] text-muted">
                {p.key}
                {p.score !== null && `, match ${p.score}`}
              </span>
            </div>
          </article>
        ))}
        {decided.length > 0 && (
          <ul className="text-sm">
            {decided.map((p) => {
              const [label, tone] = STATUS[p.status];
              return (
                <li key={p.key} className="flex items-start justify-between gap-3 border-t border-line py-2 first:border-0">
                  <span>
                    {p.title}
                    <JiraLink url={p.url} />
                  </span>
                  <Badge tone={tone}>{label}</Badge>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Card>
  );
}
