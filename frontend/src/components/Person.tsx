import { initials } from "../lib";

export function Person({ name, detail }: { name: string; detail: string }) {
  return (
    <>
      <span
        aria-hidden="true"
        className="grid size-8 shrink-0 place-items-center rounded-full bg-navy text-xs font-medium text-white"
      >
        {initials(name)}
      </span>
      <span className="min-w-0">
        <span className="block truncate">{name}</span>
        <span className="block truncate text-[13px] font-normal text-muted">{detail}</span>
      </span>
    </>
  );
}
