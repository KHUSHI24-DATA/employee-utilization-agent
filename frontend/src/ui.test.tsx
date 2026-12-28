import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { applyEvent, newExchange, toolsOf } from "./chat";
import { Approvals } from "./components/Approvals";
import { ExchangeView } from "./components/ExchangeView";
import type { AgentEvent, Proposal } from "./types";

afterEach(cleanup);

const proposal: Proposal = {
  key: "CHG-501", kind: "move", status: "pending", title: "Move 8 h", detail: "Grace goes from 120% to 100%.", note: "", score: 75, url: null,
};
const play = (...events: AgentEvent[]) => events.reduce(applyEvent, newExchange("1", "Who is overloaded?"));

it("shows approve buttons only to the resource manager", () => {
  const { rerender } = render(<Approvals proposals={[proposal]} canDecide onDecided={() => undefined} />);
  expect(screen.getByRole("button", { name: "Approve Move 8 h" })).toBeTruthy();
  rerender(<Approvals proposals={[proposal]} canDecide={false} onDecided={() => undefined} />);
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when every figure was found, and names one that was not", () => {
  const text: AgentEvent = { type: "text", step: 1, text: "Elena is at 130%." };
  const done: AgentEvent = { type: "done", seconds: 1 };
  const { rerender } = render(<ExchangeView exchange={play(text, { type: "numbers", checked: 1, unmatched: [] }, done)} onSource={() => undefined} />);
  expect(screen.getByText(/found in the records/)).toBeTruthy();
  rerender(<ExchangeView exchange={play(text, { type: "numbers", checked: 1, unmatched: ["137%"] }, done)} onSource={() => undefined} />);
  expect(screen.getByText(/Not found in the records: 137%/)).toBeTruthy();
});

it("keeps tool calls in order and fills in their results", () => {
  const started: AgentEvent = { type: "tool_started", id: "a", step: 1, name: "get_workload", label: "Check", system: "Projects", changes: false, args: {} };
  const finished: AgentEvent = { type: "tool_finished", id: "a", status: "ok", summary: "3 people overloaded", result: {}, milliseconds: 4 };
  expect(toolsOf(play(started, finished))[0]).toMatchObject({ status: "ok", summary: "3 people overloaded" });
});
