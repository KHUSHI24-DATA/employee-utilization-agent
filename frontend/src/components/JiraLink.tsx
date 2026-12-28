import { ExternalLink } from "lucide-react";

/** Shown only when the tasks come from Jira. */
export function JiraLink({ url }: { url?: string | null }) {
  if (!url) return null;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="ml-2 inline-flex items-center gap-1 whitespace-nowrap font-normal text-info hover:underline">
      {url.split("/").pop()}
      <ExternalLink size={13} aria-label="opens in Jira" />
    </a>
  );
}
