import { Check, ChevronsUpDown } from "lucide-react";
import { DropdownMenu } from "radix-ui";
import type { DirectoryPerson } from "../types";
import { Person } from "./Person";

interface Props {
  people: DirectoryPerson[];
  current: DirectoryPerson;
  onSelect: (id: string) => void;
}

export function ProfileMenu({ people, current, onSelect }: Props) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        aria-label={`Switch profile, now ${current.name}`}
        className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left font-medium text-navy transition-colors hover:bg-tint data-[state=open]:bg-tint"
      >
        <Person name={current.name} detail={current.title} />
        <ChevronsUpDown size={16} className="ml-auto shrink-0 text-muted" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          side="top"
          align="start"
          sideOffset={6}
          className="z-10 max-h-[70vh] w-64 animate-enter overflow-y-auto rounded-lg border border-line bg-white p-1 shadow-lg"
        >
          <DropdownMenu.Label className="px-2.5 py-1.5 text-[13px] font-medium text-muted">Switch profile</DropdownMenu.Label>
          <DropdownMenu.RadioGroup value={current.person_id} onValueChange={onSelect}>
            {people.map((person) => (
              <DropdownMenu.RadioItem
                key={person.person_id}
                value={person.person_id}
                className="flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-1.5 text-navy outline-none data-[highlighted]:bg-tint"
              >
                <Person name={person.name} detail={person.title} />
                <DropdownMenu.ItemIndicator className="ml-auto shrink-0">
                  <Check size={16} />
                </DropdownMenu.ItemIndicator>
              </DropdownMenu.RadioItem>
            ))}
          </DropdownMenu.RadioGroup>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
