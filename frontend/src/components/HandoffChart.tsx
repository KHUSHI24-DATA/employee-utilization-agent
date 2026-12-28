import type { Handoff } from "../types";

const OFFICES: [string, number, number][] = [
  ["Chicago", 15, 23],
  ["Bengaluru", 3.5, 11.5],
  ["London", 9, 17],
];
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"];
const label = (hour: number) => `${DAYS[Math.floor(hour / 24)] ?? ""} ${String(hour % 24).padStart(2, "0")}:00`;

/** Who works on the urgent task and when. Pale blocks are office hours, dark blocks are this task. */
export function HandoffChart({ handoff }: { handoff: Handoff }) {
  const from = 12;
  const to = Math.max(48, Math.ceil(Math.max(...handoff.legs.map((leg) => leg.ends)) / 12) * 12);
  const x = (hour: number) => `${((hour - from) / (to - from)) * 100}%`;
  const w = (hours: number) => `${(hours / (to - from)) * 100}%`;
  const ticks = Array.from({ length: (to - from) / 12 + 1 }, (_, i) => from + i * 12);
  return (
    <div>
      {OFFICES.map(([office, opens, closes]) => (
        <div key={office} className="grid grid-cols-[5.5rem_minmax(0,1fr)] items-center gap-3 py-1">
          <span className="text-sm">{office}</span>
          <div className="relative h-9 overflow-hidden rounded bg-canvas">
            {[0, 24, 48, 72, 96].map((day) => {
              const a = Math.max(from, opens + day);
              const b = Math.min(to, closes + day);
              return b > a && <div key={day} className="absolute inset-y-0 rounded bg-[#cfd9e6]" style={{ left: x(a), width: w(b - a) }} />;
            })}
            {handoff.legs
              .filter((leg) => leg.office === office)
              .map((leg) => (
                <div
                  key={leg.starts}
                  title={`${leg.name}, ${leg.hours} hours, ${leg.when}`}
                  className="absolute inset-y-0 overflow-hidden rounded bg-navy text-center text-[13px] leading-9 font-medium whitespace-nowrap text-white"
                  style={{ left: x(leg.starts), width: w(leg.hours) }}
                >
                  {leg.name.split(" ")[0]}, {leg.hours} h
                </div>
              ))}
          </div>
        </div>
      ))}
      <div className="relative ml-[6.25rem] h-5 text-xs text-muted">
        {ticks.map((tick, i) => (
          <span
            key={tick}
            className="absolute whitespace-nowrap"
            style={i === ticks.length - 1 ? { right: 0 } : { left: x(tick), transform: i ? "translateX(-50%)" : undefined }}
          >
            {label(tick)}
          </span>
        ))}
      </div>
      <ol className="mt-3 space-y-1 text-sm">
        {handoff.legs.map((leg) => (
          <li key={leg.starts}>
            <span className="font-medium">{leg.name}</span>, {leg.hours} h, {leg.when}. <span className="text-muted">{leg.handover}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
