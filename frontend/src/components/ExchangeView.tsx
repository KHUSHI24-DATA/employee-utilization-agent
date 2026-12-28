import { useCallback, useState } from "react";
import type { Exchange } from "../chat";
import { ShieldCheck } from "lucide-react";
import type { NumberCheck, Source } from "../types";
import { BrandLoader } from "./BrandLoader";
import { StreamedText } from "./StreamedText";
import { ToolCall } from "./ToolCall";
import { Notice } from "./ui";

function activity(exchange: Exchange): string | null {
  const last = exchange.parts.at(-1);
  if (!last) return "Thinking";
  if (last.kind === "text") return null;
  const waiting = last.tools.filter((tool) => tool.status === "running");
  if (waiting.length) return waiting.some((t) => t.changes) ? "Checking the rules" : waiting[0].label;
  return "Putting it together";
}

/** The server compares every hour and percentage in the answer with what the tools returned. */
function Figures({ checked, unmatched }: NumberCheck) {
  if (unmatched.length)
    return <Notice tone="warn">Not found in the records: {unmatched.join(", ")}. Check this figure before you use it.</Notice>;
  if (!checked) return null;
  return (
    <p className="flex items-center gap-1.5 text-[13px] text-good">
      <ShieldCheck size={15} aria-hidden="true" />
      {checked === 1 ? "The figure in this answer was" : `All ${checked} figures in this answer were`} found in the records
    </p>
  );
}

export function ExchangeView({ exchange, onSource }: { exchange: Exchange; onSource: (source: Source) => void }) {
  const running = exchange.state === "running";
  const [settled, setSettled] = useState(true);
  const onSettled = useCallback((value: boolean) => setSettled(value), []);
  const status = running ? activity(exchange) : null;

  return (
    <article className="space-y-4">
      <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-navy px-3.5 py-2 text-white">{exchange.question}</p>
      {exchange.parts.map((part, i) =>
        part.kind === "text" ? (
          <StreamedText
            key={i}
            text={part.text}
            sources={exchange.sources}
            live={running}
            onSource={onSource}
            onSettled={i === exchange.parts.length - 1 ? onSettled : undefined}
          />
        ) : (
          <ol key={i} aria-label="Tool calls" className="space-y-0.5">
            {part.tools.map((tool) => (
              <ToolCall key={tool.id} tool={tool} />
            ))}
          </ol>
        ),
      )}
      {status && (
        <p role="status" className="flex items-center gap-3 text-muted">
          <BrandLoader size={30} />
          {status}
        </p>
      )}
      {exchange.state === "error" && <Notice tone="bad">{exchange.error}</Notice>}
      {exchange.state === "stopped" && (
        <Notice tone="neutral">Stopped. Any change that was already under way is in the activity log.</Notice>
      )}
      {settled && exchange.sources.some((s) => !s.verified) && (
        <Notice tone="warn">A citation could not be matched to a guide. Treat this answer with care.</Notice>
      )}
      {settled && exchange.state === "done" && exchange.numbers && <Figures {...exchange.numbers} />}
    </article>
  );
}
