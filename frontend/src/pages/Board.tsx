import { Approvals } from "../components/Approvals";
import { HandoffChart } from "../components/HandoffChart";
import { LoadBar } from "../components/LoadBar";
import { Card, Notice } from "../components/ui";
import { cx } from "../lib";
import type { Metrics, PersonRow, Snapshot } from "../types";

function Figure({ label, before, now, bad }: { label: string; before: string; now: string; bad: boolean }) {
  return (
    <div className="rounded-lg border border-line bg-white px-4 py-3">
      <p className="text-sm text-muted">{label}</p>
      <p className={cx("mt-1 text-3xl font-semibold", bad ? "text-bad" : "text-navy")}>{now}</p>
      <p className="mt-0.5 text-[13px] text-muted">{before === now ? "No change yet" : `Was ${before} at the start`}</p>
    </div>
  );
}

function Figures({ before, current, handoff, approved }: { before: Metrics; current: Metrics; handoff: Snapshot["handoff"]; approved: boolean }) {
  const alone = handoff ? `${handoff.one_person_elapsed_hours} h` : "None";
  return (
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <Figure label="People overloaded" before={`${before.overloaded}`} now={`${current.overloaded}`} bad={current.overloaded > 0} />
      <Figure label="More than half the week free" before={`${before.has_room}`} now={`${current.has_room}`} bad={false} />
      <Figure label="Requests without an owner" before={`${before.requests_waiting}`} now={`${current.requests_waiting}`} bad={false} />
      <Figure
        label="Time to finish urgent work"
        before={alone}
        now={approved && handoff ? `${handoff.handoff_elapsed_hours} h` : alone}
        bad={false}
      />
    </div>
  );
}

function People({ people, teams }: { people: PersonRow[]; teams: NonNullable<Snapshot["teams"]> }) {
  const scale = Math.max(56, ...people.map((p) => p.planned_hours));
  return (
    <Card
      title="Who is working on what"
      aside={
        <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-muted">
          <span className="flex items-center gap-1.5"><i className="size-3 rounded-sm bg-navy" />Planned</span>
          <span className="flex items-center gap-1.5"><i className="size-3 rounded-sm bg-[#2f7fd6]" />Moved by an approved change</span>
          <span className="flex items-center gap-1.5"><i className="h-3 w-0.5 bg-ink" />Full week</span>
          <span className="flex items-center gap-1.5"><i className="h-1 w-4 rounded bg-bad" />Over</span>
        </span>
      }
    >
      {teams.map((team) => (
        <section key={team.team} className="mt-3 first:mt-1">
          <h3 className="flex justify-between border-b border-line pb-1 text-sm font-semibold text-navy">
            {team.team}
            <span className="font-normal text-muted">{team.percent}% used</span>
          </h3>
          {people
            .filter((p) => p.team === team.team)
            .map((p) => (
              <div key={p.person_id} className="grid grid-cols-[9.5rem_minmax(0,1fr)_7rem] items-center gap-4 py-2 text-sm">
                <span className="min-w-0">
                  <span className="block truncate font-medium">{p.name}</span>
                  <span className="block text-[13px] text-muted">
                    {p.office}
                    {p.away_hours > 0 && `, away ${p.away_hours} h`}
                  </span>
                </span>
                <LoadBar person={p} scale={scale} names />
                <span className={cx("text-right", p.hours_over > 0 && "font-medium text-bad")}>
                  {p.percent}%
                  <span className="block text-[13px]">
                    {p.hours_over > 0 ? `${p.hours_over} h over` : `${p.available_hours - p.planned_hours} h free`}
                  </span>
                </span>
              </div>
            ))}
        </section>
      ))}
    </Card>
  );
}

function Skills({ skills }: { skills: NonNullable<Snapshot["skills"]> }) {
  const top = Math.max(...skills.flatMap((s) => [s.needed_hours, s.available_hours]));
  return (
    <Card title="Hours needed and available for each skill">
      <p className="mb-2 text-sm text-muted">
        Needed includes new requests. Each person is counted once, under their main skill.
      </p>
      {skills.map((s) => {
        const short = s.needed_hours > s.available_hours;
        return (
          <div key={s.skill} className="grid grid-cols-[6.5rem_minmax(0,1fr)_8.5rem] items-center gap-4 border-t border-line py-2 text-sm first-of-type:border-0">
            <span className="font-medium">{s.skill}</span>
            <div className="space-y-0.5">
              <div className={cx("h-2.5 rounded-r", short ? "bg-bad" : "bg-navy")} style={{ width: `${(s.needed_hours / top) * 100}%` }} />
              <div className="h-2.5 rounded-r bg-[#b7c3d1]" style={{ width: `${(s.available_hours / top) * 100}%` }} />
            </div>
            <span className="text-right">
              <span className={cx("block", short && "font-medium text-bad")}>{s.needed_hours} h needed</span>
              <span className="block text-[13px] text-muted">{s.available_hours} h available</span>
            </span>
          </div>
        );
      })}
    </Card>
  );
}

export function Board({ snapshot, manager, onDecided }: { snapshot: Snapshot; manager: boolean; onDecided: () => Promise<void> }) {
  const { before, current, people, teams, skills, handoff } = snapshot;
  return (
    <section className="min-w-0 flex-1 overflow-y-auto p-8">
      <div className="mx-auto max-w-6xl space-y-4">
        <header>
          <h1 className="text-2xl font-semibold text-navy">Workload board</h1>
          <p className="mt-1 text-muted">Week of January 11. Sample company, people and hours.{snapshot.tasks_from && ` Tasks come from ${snapshot.tasks_from}.`}
            {snapshot.tasks_from?.startsWith("Jira") && " Click a task to open its ticket."}</p>
        </header>
        {snapshot.problem && <Notice tone="warn">{snapshot.problem}</Notice>}
        {before && current && <Figures before={before} current={current} handoff={handoff} approved={!!snapshot.handoff_approved} />}
        {(manager || snapshot.proposals.length > 0) && !snapshot.problem && (
          <Approvals proposals={snapshot.proposals} canDecide={manager} onDecided={onDecided} />
        )}
        {people && teams && <People people={people} teams={teams} />}
        {handoff && (
          <Card
            title={`${handoff.task}: ${handoff.handoff_elapsed_hours} hours across offices, ${handoff.one_person_elapsed_hours} with one person`}
            aside={<span className="text-sm text-muted">{snapshot.handoff_approved ? "Approved" : "Not approved yet"}</span>}
          >
            <p className="mb-2 text-sm text-muted">Pale blocks are office hours. Dark blocks are this task. Times are UTC.</p>
            <HandoffChart handoff={handoff} />
          </Card>
        )}
        {skills && <Skills skills={skills} />}
        {snapshot.gaps?.map((g) => (
          <Notice key={g.skill} tone="warn">
            {g.detail} Move the start date, reduce the scope or bring in temporary help.
          </Notice>
        ))}
        {before && <p className="text-[13px] text-muted">Illustrative results, calculated from sample data.</p>}
      </div>
    </section>
  );
}
