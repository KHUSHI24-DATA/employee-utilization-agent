import { BookOpen, ChartNoAxesGantt, ScrollText, ShieldCheck, UserRound, UsersRound, type LucideIcon } from "lucide-react";
import { cx } from "../lib";
import type { Directory, View } from "../types";
import { ProfileMenu } from "./ProfileMenu";
import { Badge } from "./ui";

export type Page = "assistant" | "board" | "activity" | "guides";

const VIEWS: { id: View; label: string; icon: LucideIcon }[] = [
  { id: "manager", label: "Resource manager", icon: ShieldCheck },
  { id: "lead", label: "Team lead", icon: UsersRound },
  { id: "member", label: "Team member", icon: UserRound },
];

interface Props {
  view: View;
  page: Page;
  scope: string;
  directory: Directory;
  waiting: number;
  onView: (view: View) => void;
  onPage: (page: Page) => void;
  onScope: (scope: string) => void;
}

const item = (active: boolean) =>
  cx(
    "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors",
    active ? "bg-tint font-medium text-navy" : "text-muted hover:bg-tint/60 hover:text-navy",
  );

const Heading = ({ children }: { children: string }) => (
  <h2 className="px-2.5 pb-1.5 text-[13px] font-medium text-muted">{children}</h2>
);

export function Sidebar({ view, page, scope, directory, waiting, onView, onPage, onScope }: Props) {
  const current = directory.people.find((p) => p.person_id === scope);
  return (
    <aside className="flex w-60 shrink-0 flex-col gap-7 overflow-y-auto border-r border-line bg-white px-3 py-5">
      <div className="px-1.5">
        <img src="/logo.png" alt="Datacolor" className="h-6" />
        <p className="mt-2 mb-1.5 px-1 text-sm text-muted">Employee utilization</p>
        <span className="px-1">
          <Badge tone="info">Simulation</Badge>
        </span>
      </div>
      <nav aria-label="Views">
        <Heading>View as</Heading>
        <div className="space-y-0.5">
          {VIEWS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              aria-current={view === id && page === "assistant" ? "page" : undefined}
              className={item(view === id && page === "assistant")}
              onClick={() => onView(id)}
            >
              <Icon size={17} />
              {label}
            </button>
          ))}
        </div>
      </nav>
      {view === "lead" && (
        <div>
          <Heading>Team</Heading>
          <ul className="space-y-0.5">
            {directory.teams.map((team) => (
              <li key={team}>
                <button type="button" aria-pressed={team === scope} className={item(team === scope)} onClick={() => onScope(team)}>
                  {team}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-auto space-y-0.5">
        {view !== "member" && (
          <>
            <button type="button" aria-current={page === "board" ? "page" : undefined} className={item(page === "board")} onClick={() => onPage("board")}>
              <ChartNoAxesGantt size={17} />
              Workload board
              {waiting > 0 && (
                <span className="ml-auto rounded bg-warn-tint px-1.5 text-[13px] font-medium text-warn" aria-label={`${waiting} waiting for approval`}>
                  {waiting}
                </span>
              )}
            </button>
            <button type="button" aria-current={page === "activity" ? "page" : undefined} className={item(page === "activity")} onClick={() => onPage("activity")}>
              <ScrollText size={17} />
              Activity log
            </button>
          </>
        )}
        <button type="button" aria-current={page === "guides" ? "page" : undefined} className={item(page === "guides")} onClick={() => onPage("guides")}>
          <BookOpen size={17} />
          {view === "member" ? "Guides" : "Guides and rules"}
        </button>
        {view === "member" && current && (
          <div className="mt-2 border-t border-line pt-3">
            <ProfileMenu people={directory.people} current={current} onSelect={onScope} />
          </div>
        )}
      </div>
    </aside>
  );
}
