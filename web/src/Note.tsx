import type { ReactNode } from "react";
import type { Finding } from "./types";

interface Props {
  finding: Finding;
  selected: string | null;
  onShow: (id: string, byKeyboard: boolean) => void;
  children: ReactNode;
}

/** A finding is a button when its words are marked in an email, plain text when they aren't. */
export default function Note({ finding, selected, onShow, children }: Props) {
  const id = `note-${finding.id}`;
  const className = `note ${finding.kind}`;
  if (!finding.quoted) {
    return <div id={id} className={className}>{children}</div>;
  }
  return (
    <button type="button" id={id} className={className} aria-pressed={selected === finding.id}
      onClick={(event) => onShow(finding.id, event.detail === 0)}>
      {children}
    </button>
  );
}
