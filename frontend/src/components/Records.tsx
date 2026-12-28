import { useState, type ReactNode } from "react";
import { api } from "../api";
import { count, LOAD } from "../format";
import type { PersonRow, Snapshot, View } from "../types";
import { Approvals } from "./Approvals";
import { JiraLink } from "./JiraLink";
import { LoadBar } from "./LoadBar";
import { Badge, Button, Card, Notice } from "./ui";

const Row = ({ children }: { children: ReactNode }) => (
  <li className="flex items-start justify-between gap-3 border-t border-line py-2 first:border-0">{children}</li>
);
const Empty = ({ children }: { children: ReactNode }) => <p className="text-sm text-muted">{children}</p>;

function PersonLoad({ person, showTeam = false }: { person: PersonRow; showTeam?: boolean }) {
  const [label, tone] = LOAD[person.state];
  return (
    <li className="border-t border-line py-2.5 first:border-0">
      <div className="flex items-center justify-between gap-3">
        <span>
          {person.name}
          <span className="ml-1.5 text-[13px] text-muted">{person.percent}%</span>
          <span className="block text-[13px] text-muted">{showTeam ? `${person.team}, ${person.office}` : person.title}</span>
        </span>
        <Badge tone={tone}>{label}</Badge>
      </div>
      <div className="mt-2">
        <LoadBar person={person} scale={Math.max(56, person.planned_hours)} />
      </div>
    </li>
  );
}

interface SideProps {
  snapshot: Snapshot;
  onDecided: () => Promise<void>;
  onAsk?: (question: string) => void;
}

function Manager({ snapshot, onDecided, onAsk }: SideProps) {
  const { current, people = [], requests = [], gaps = [], help } = snapshot;
  if (!current) return null;
  const busy = people.filter((p) => p.state === "overloaded").sort((a, b) => b.percent - a.percent);
  return (
    <>
      <Card title="This week" aside={<span className="text-sm text-muted">{current.percent_used}% used in total</span>}>
        <p className="text-sm">
          {count(current.overloaded, "person is", "people are")} overloaded and {count(current.has_room, "person has", "people have")} more
          than half the week free.
        </p>
        {busy.length > 0 && (
          <ul className="mt-2 text-sm">
            {busy.map((p) => (
              <PersonLoad key={p.person_id} person={p} showTeam />
            ))}
          </ul>
        )}
      </Card>
      <Approvals proposals={snapshot.proposals} canDecide onDecided={onDecided} />
      <HelpCard title="Requests for help" help={help} onSolve={(key) => api.solveHelp(key, "manager", "all")} onAsk={onAsk} onDecided={onDecided} />
      <Card title="New requests">
        {requests.length ? (
          <ul className="text-sm">
            {requests.map((t) => (
              <Row key={t.task_id}>
                <span>
                  {t.name}
                  <JiraLink url={t.url} />
                  <span className="block text-[13px] text-muted">
                    {t.skill}, level {t.level} or higher
                  </span>
                </span>
                <span className="shrink-0 text-muted">{t.hours} h</span>
              </Row>
            ))}
          </ul>
        ) : (
          <Empty>Every request has an owner.</Empty>
        )}
      </Card>
      {gaps.length > 0 && (
        <Card title="Skill gap">
          {gaps.map((g) => (
            <Notice key={g.skill} tone="warn">
              {g.detail}
            </Notice>
          ))}
        </Card>
      )}
    </>
  );
}

interface HelpProps {
  title: string;
  help: Snapshot["help"];
  onSolve?: (key: string) => Promise<unknown>; // only for the person who received the request
  onAsk?: (question: string) => void; // undefined while an answer is running
  onDecided?: () => Promise<void> | void;
}

function HelpCard({ title, help, onSolve, onAsk, onDecided }: HelpProps) {
  const [problem, setProblem] = useState<string | null>(null);
  const solve = async (key: string) => {
    setProblem(null);
    try {
      await onSolve?.(key);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Something went wrong.");
    }
    await onDecided?.();
  };
  if (!help.length) return null;
  return (
    <Card title={title}>
      {problem && <Notice tone="bad">{problem}</Notice>}
      <ul className="text-sm">
        {help.map((h) => (
          <Row key={h.key}>
            <span>
              {h.title}
              <span className="block text-[13px] text-muted">{h.message}</span>
              <span className="block text-[13px] text-muted">
                {h.key}, from {h.raised_by}
              </span>
              {onSolve && h.status === "open" && (
                <span className="mt-2 flex flex-wrap gap-2">
                  <Button
                    variant="primary"
                    disabled={!onAsk}
                    aria-label={`Find a solution for ${h.key}`}
                    onClick={() => onAsk?.(`Help me solve request ${h.key} from ${h.raised_by}.`)}
                  >
                    Find a solution
                  </Button>
                  <Button aria-label={`Mark ${h.key} as solved`} onClick={() => void solve(h.key)}>
                    Mark as solved
                  </Button>
                </span>
              )}
            </span>
            <Badge tone={h.status === "open" ? "info" : "good"}>{h.status === "open" ? "Open" : "Solved"}</Badge>
          </Row>
        ))}
      </ul>
    </Card>
  );
}

function Lead({ snapshot, onDecided, onAsk }: SideProps) {
  const team = snapshot.teams?.[0];
  const mine = snapshot.help.filter((h) => h.scope === team?.team);
  const received = snapshot.help.filter((h) => h.scope !== team?.team);
  return (
    <>
      <Card title="Your team" aside={team && <span className="text-sm text-muted">{team.percent}% used</span>}>
        <ul className="text-sm">{snapshot.people?.map((p) => <PersonLoad key={p.person_id} person={p} />)}</ul>
      </Card>
      {snapshot.proposals.length > 0 && <Approvals proposals={snapshot.proposals} canDecide={false} onDecided={() => undefined} />}
      <HelpCard title="Your team needs help" help={received} onSolve={(key) => api.solveHelp(key, "lead", team?.team ?? "")} onAsk={onAsk} onDecided={onDecided} />
      <HelpCard title="Your requests for help" help={mine} />
    </>
  );
}

function Member({ snapshot }: { snapshot: Snapshot }) {
  const me = snapshot.people?.[0];
  if (!me) return <Card title="Your week"><Empty>Your plan is not available right now.</Empty></Card>;
  return (
    <>
      <Card title="Your week" aside={<span className="text-sm text-muted">{me.percent}% planned</span>}>
        <p className="text-sm">
          {me.planned_hours} of {me.available_hours} hours are planned
          {me.hours_over > 0 ? `. That is ${me.hours_over} hours too many.` : "."}
        </p>
        <div className="mt-3 mb-1">
          <LoadBar person={me} scale={Math.max(56, me.planned_hours)} />
        </div>
        {me.away_hours > 0 && <p className="mt-2 text-[13px] text-muted">You are away for {me.away_hours} hours this week.</p>}
      </Card>
      <Card title="Your tasks">
        <ul className="text-sm">
          {me.tasks.map((t) => (
            <Row key={t.task_id}>
              <span>
                {t.name}
                <JiraLink url={t.url} />
                {t.moved && <span className="block text-[13px] text-muted">New for you this week</span>}
              </span>
              <span className="flex shrink-0 items-center gap-2 text-muted">
                {t.urgent && <Badge tone="warn">Urgent</Badge>}
                {t.hours} h
              </span>
            </Row>
          ))}
        </ul>
      </Card>
      {!!snapshot.handovers?.length && (
        <Card title="Your handovers">
          {snapshot.handovers.map((h) => (
            <div key={`${h.key}-${h.when}`} className="border-t border-line py-2 text-sm first:border-0">
              <p className="font-medium text-navy">
                {h.task}, {h.hours} h
                <JiraLink url={me.tasks.find((t) => t.name === h.task)?.url} />
              </p>
              <p className="text-muted">{h.when}</p>
              <p className="text-muted">{h.handover}</p>
              <details className="mt-1">
                <summary className="cursor-pointer text-info">Read the note</summary>
                <p className="mt-1 whitespace-pre-line text-muted">{h.note}</p>
              </details>
            </div>
          ))}
        </Card>
      )}
      <HelpCard title="Sent to your lead" help={snapshot.help} />
    </>
  );
}

export function Records({ view, snapshot, onDecided, onAsk }: SideProps & { view: View }) {
  if (snapshot.problem) return <Notice tone="warn">{snapshot.problem}</Notice>;
  if (view === "manager") return <Manager snapshot={snapshot} onDecided={onDecided} onAsk={onAsk} />;
  return view === "lead" ? <Lead snapshot={snapshot} onDecided={onDecided} onAsk={onAsk} /> : <Member snapshot={snapshot} />;
}
