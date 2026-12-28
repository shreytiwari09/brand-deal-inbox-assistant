import type { CSSProperties, KeyboardEvent } from "react";
import type { Email, Finding, Kind, Part } from "./types";

// Most serious first: when two findings share words, the stroke takes the first one's colour.
const ORDER: Kind[] = ["problem", "warning", "unknown", "fact", "good"];

interface Props {
  email: Email;
  findings: Map<string, Finding>;
  numbers: Map<string, number>; // the findings that have a numbered note
  selected: string | null;
  onSelect: (id: string) => void;
}

export default function MarkedEmail({ email, findings, numbers, selected, onSelect }: Props) {
  let stroke = 0;

  const render = (parts: Part[]) =>
    parts.map((part, index) => {
      const found = part.findings.flatMap((id) => findings.get(id) ?? []);
      if (found.length === 0) return part.text;
      found.sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind));
      const at = found.findIndex((finding) => finding.id === selected);
      const press = () => onSelect(found[(at + 1) % found.length].id);
      const onKeyDown = (event: KeyboardEvent) => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        press();
      };
      // A number goes after the last words of its finding.
      const later = parts.slice(index + 1);
      const keys = found.filter((finding) => numbers.has(finding.id) && !later.some((p) => p.findings.includes(finding.id)));
      return (
        <mark key={index} className={found[0].kind} role="button" tabIndex={0}
          aria-pressed={at >= 0} title={found.map((finding) => finding.text).join("\n")}
          data-findings={found.map((finding) => finding.id).join(" ")}
          data-n={keys.map((finding) => numbers.get(finding.id)).join(" ") || undefined}
          style={{ "--order": stroke++ } as CSSProperties}
          onClick={press} onKeyDown={onKeyDown}>
          {part.text}
        </mark>
      );
    });

  return (
    <article className="paper">
      <header>
        <h3>{render(email.subject)}</h3>
        <p className="meta">
          <span>From {email.from}</span>
          <span>{email.date}</span>
        </p>
      </header>
      <div className="body">{render(email.body)}</div>
    </article>
  );
}
