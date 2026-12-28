import { Download, FileText, Scale } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import { BrandLoader } from "../components/BrandLoader";
import { Notice } from "../components/ui";
import { longDate } from "../format";
import { cx } from "../lib";
import type { Guide, Handbook, View } from "../types";

const RULES = "Planning rules";
const AUDIENCE: Record<string, string> = { all: "Everyone", manager: "Resource manager", lead: "Team lead" };

/** The full guides behind the answers, and the rules behind the decisions. `citation` is a section to open first. */
export function Guides({ view, citation }: { view: View; citation: string | null }) {
  const [book, setBook] = useState<Handbook | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(citation?.split(" §")[0] ?? null);

  useEffect(() => {
    api.guides(view).then(setBook, (error: Error) => setProblem(error.message));
  }, [view]);

  if (problem) return <div className="flex-1 p-8"><Notice tone="bad">{problem}</Notice></div>;
  if (!book) return <div className="grid h-40 flex-1 place-items-center"><BrandLoader size={40} /></div>;

  const guide = book.guides.find((g) => g.title === open) ?? (open === RULES ? undefined : book.guides[0]);
  const link = (title: string, active: boolean, Icon: typeof FileText) => (
    <li key={title}>
      <button
        type="button"
        aria-current={active ? "page" : undefined}
        onClick={() => setOpen(title)}
        className={cx(
          "flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors",
          active ? "bg-tint font-medium text-navy" : "text-muted hover:bg-tint/60 hover:text-navy",
        )}
      >
        <Icon size={17} className="mt-1 shrink-0" />
        {title}
      </button>
    </li>
  );

  return (
    <>
      <nav aria-label="Guides" className="w-64 shrink-0 overflow-y-auto border-r border-line px-3 py-6">
        <h2 className="px-2.5 pb-1.5 text-[13px] font-medium text-muted">Guides</h2>
        <ul className="space-y-0.5">{book.guides.map((g) => link(g.title, g === guide, FileText))}</ul>
        {book.rules.length > 0 && (
          <>
            <h2 className="px-2.5 pt-6 pb-1.5 text-[13px] font-medium text-muted">Rules</h2>
            <ul>{link(RULES, !guide, Scale)}</ul>
          </>
        )}
      </nav>
      {guide ? (
        <GuideView key={guide.id} guide={guide} view={view} citation={citation} />
      ) : (
        <div className="min-w-0 flex-1 overflow-y-auto p-8">
          <div className="mx-auto max-w-3xl">
            <Rules rules={book.rules} />
          </div>
        </div>
      )}
    </>
  );
}

const button = "inline-flex items-center gap-2 rounded-md border border-line bg-white px-3 py-1.5 text-sm font-medium text-navy hover:bg-tint";

/** The PDF by default. A source opens the text instead, because there the exact section can be marked. */
function GuideView({ guide, view, citation }: { guide: Guide; view: View; citation: string | null }) {
  const [pdf, setPdf] = useState(!citation?.startsWith(`${guide.title} §`));
  const file = (kind: "pdf" | "docx") => `/api/guides/${guide.id}/${kind}?view=${view}`;
  const tab = (label: string, active: boolean) => (
    <button
      type="button"
      aria-pressed={active}
      onClick={() => setPdf(label === "PDF")}
      className={cx("rounded px-3 py-1 text-sm font-medium", active ? "bg-navy text-white" : "text-muted hover:text-navy")}
    >
      {label}
    </button>
  );
  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <header className="flex flex-wrap items-center gap-2 border-b border-line px-6 py-2.5">
        <div className="mr-auto flex rounded-md border border-line bg-white p-0.5" role="group" aria-label="Show as">
          {tab("PDF", pdf)}
          {tab("Text", !pdf)}
        </div>
        <a className={button} href={file("pdf")} download={`${guide.id}.pdf`}>
          <Download size={15} />
          Download PDF
        </a>
        <a className={button} href={file("docx")} download={`${guide.id}.docx`}>
          <Download size={15} />
          Download Word
        </a>
      </header>
      {pdf ? (
        <iframe title={`${guide.title}, PDF`} src={`${file("pdf")}#view=FitH&navpanes=0`} className="min-h-0 w-full flex-1" />
      ) : (
        <GuideScroll citation={citation}>
          <GuideText guide={guide} citation={citation} />
        </GuideScroll>
      )}
    </div>
  );
}

function GuideScroll({ citation, children }: { citation: string | null; children: ReactNode }) {
  useEffect(() => {
    if (citation) document.getElementById(citation)?.scrollIntoView({ block: "start" });
  }, [citation]);
  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-8">
      <div className="mx-auto max-w-3xl">{children}</div>
    </div>
  );
}

function GuideText({ guide, citation }: { guide: Guide; citation: string | null }) {
  return (
    <article>
      <h1 className="text-2xl font-semibold text-navy">{guide.title}</h1>
      <p className="mt-1 text-sm text-muted">
        Owner: {guide.owner}. Version {guide.version}, from {longDate(guide.effective)}. For: {AUDIENCE[guide.audience] ?? guide.audience}.
      </p>
      <p className="mt-1 text-sm text-muted">Sample guide, written for this demo.</p>
      {guide.sections.map((s) => {
        const id = `${guide.title} ${s.section}`;
        return (
          <section key={id} id={id} className={cx("mt-4 scroll-mt-4 rounded-lg border bg-white px-5 py-4", id === citation ? "border-navy" : "border-line")}>
            <h2 className="font-semibold text-navy">
              <span className="mr-2 font-normal text-muted">{s.section}</span>
              {s.heading}
            </h2>
            <p className="mt-1.5 whitespace-pre-line">{s.text}</p>
          </section>
        );
      })}
    </article>
  );
}

function Rules({ rules }: { rules: Handbook["rules"] }) {
  return (
    <article>
      <h1 className="text-2xl font-semibold text-navy">{RULES}</h1>
      <p className="mt-1 text-muted">These rules are fixed in code. The AI cannot change them or skip them.</p>
      <ul className="mt-5 rounded-lg border border-line bg-white">
        {rules.map((r) => (
          <li key={r.code} className="grid grid-cols-[6rem_minmax(0,1fr)] gap-4 border-t border-line px-5 py-3.5 first:border-0">
            <span className="font-medium text-info">{r.code}</span>
            <span>
              <span className="block font-semibold text-navy">{r.title}</span>
              {r.meaning}
            </span>
          </li>
        ))}
      </ul>
    </article>
  );
}
