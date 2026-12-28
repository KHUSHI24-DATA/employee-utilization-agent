import type { PersonRow } from "../types";
import { cx } from "../lib";

/** One person's week: a block for each task, against a mark at a full week. Red is what does not fit. */
export function LoadBar({ person, scale, names = false }: { person: PersonRow; scale: number; names?: boolean }) {
  const width = (hours: number) => `${(hours / scale) * 100}%`;
  let at = 0;
  return (
    <div className={cx("relative", names ? "h-8" : "h-2.5")}>
      <div className="absolute inset-y-0 left-0 rounded bg-tint" style={{ width: width(person.available_hours) }} />
      {person.tasks.map((task) => {
        const left = at;
        at += task.hours;
        const link = names && task.url;
        const Block = link ? "a" : "div"; // on the board, a task from Jira opens its ticket
        return (
          <Block
            key={task.task_id}
            {...(link && { href: link, target: "_blank", rel: "noreferrer" })}
            title={`${task.name}, ${task.hours} hours${task.urgent ? ", urgent" : ""}${task.moved ? ", moved by an approved change" : ""}${link ? `. Opens ${link.split("/").pop()} in Jira` : ""}`}
            className={cx(
              "absolute inset-y-0 overflow-hidden rounded-[4px] border-r-2 border-white px-1.5 text-xs leading-8 whitespace-nowrap text-white transition-[left,width] duration-500",
              task.moved ? "bg-[#2f7fd6]" : "bg-navy",
              link && "hover:underline focus-visible:outline-2 focus-visible:outline-ink",
            )}
            style={{ left: width(left), width: width(task.hours) }}
          >
            {names && task.name}
          </Block>
        );
      })}
      {person.hours_over > 0 && (
        <div
          aria-hidden="true"
          className="absolute -bottom-1 h-1 rounded bg-bad"
          style={{ left: width(person.available_hours), width: width(person.hours_over) }}
        />
      )}
      <div aria-hidden="true" className="absolute -inset-y-1 w-0.5 bg-ink ring-2 ring-white" style={{ left: width(person.available_hours) }} />
    </div>
  );
}
