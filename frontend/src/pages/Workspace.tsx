import { useEffect, useState } from "react";
import { assistantFor } from "../assistants";
import { BrandLoader } from "../components/BrandLoader";
import { Conversation } from "../components/Conversation";
import { Records } from "../components/Records";
import { Sidebar, type Page } from "../components/Sidebar";
import { Notice } from "../components/ui";
import { chatKey, useChat } from "../hooks/useChat";
import { usePlanning } from "../hooks/usePlanning";
import { onAnnouncement } from "../lib";
import type { View } from "../types";
import { Activity } from "./Activity";
import { Board } from "./Board";
import { Guides } from "./Guides";

export function Workspace() {
  const [view, setView] = useState<View>("manager");
  const [page, setPage] = useState<Page>("assistant");
  const [team, setTeam] = useState("Quality");
  const [citation, setCitation] = useState<string | null>(null); // the guide section to open first
  const [person, setPerson] = useState("P-101");
  const scope = view === "manager" ? "all" : view === "lead" ? team : person;
  const { directory, snapshot, events, problem, refresh } = usePlanning(view, scope);

  const chat = useChat(
    (event) => {
      if (event.type === "tool_finished" && ["proposed", "submitted"].includes(event.status)) void refresh();
    },
    () => void refresh(),
  );

  const { clear } = chat;
  useEffect(
    () =>
      onAnnouncement((message) => {
        if (message === "reset") clear();
        void refresh();
      }),
    [clear, refresh],
  );

  const key = chatKey(view, scope);
  const name = view === "lead" ? team : (directory.people.find((p) => p.person_id === person)?.name ?? "");
  const loading = (
    <div className="grid h-40 flex-1 place-items-center">
      <BrandLoader size={40} />
    </div>
  );

  return (
    <div className="flex h-full">
      <Sidebar
        view={view}
        page={page}
        scope={scope}
        directory={directory}
        waiting={view === "manager" ? (snapshot?.proposals.filter((p) => p.status === "pending").length ?? 0) : 0}
        onView={(next) => {
          setView(next);
          setPage("assistant");
        }}
        onPage={(next) => {
          setCitation(null);
          setPage(next);
        }}
        onScope={view === "lead" ? setTeam : setPerson}
      />
      <main className="flex min-w-0 flex-1 flex-col">
        {problem && (
          <div className="p-4 pb-0">
            <Notice tone="bad">{problem}</Notice>
          </div>
        )}
        <div className="flex min-h-0 flex-1">
          {page === "assistant" && (
            <>
              <Conversation
                key={key}
                assistant={assistantFor(view, name)}
                exchanges={chat.chats[key] ?? []}
                running={chat.running === key}
                blocked={chat.running !== null && chat.running !== key}
                onSend={(question) => void chat.send(view, scope, question)}
                onStop={chat.stop}
                onRestart={() => chat.restart(key)}
                onOpenGuide={(next) => {
                  setCitation(next);
                  setPage("guides");
                }}
              />
              <aside aria-label="Records" className="w-[23rem] shrink-0 space-y-3 overflow-y-auto border-l border-line p-4 max-lg:hidden">
                {snapshot ? (
                  <Records
                    view={view}
                    snapshot={snapshot}
                    onDecided={refresh}
                    onAsk={chat.running === null ? (question) => void chat.send(view, scope, question) : undefined}
                  />
                ) : (
                  loading
                )}
              </aside>
            </>
          )}
          {page === "board" && (snapshot ? <Board snapshot={snapshot} manager={view === "manager"} onDecided={refresh} /> : loading)}
          {page === "guides" && <Guides key={view} view={view} citation={citation} />}
          {page === "activity" && <Activity events={events} name={view === "manager" ? "all teams" : team} />}
        </div>
      </main>
    </div>
  );
}
