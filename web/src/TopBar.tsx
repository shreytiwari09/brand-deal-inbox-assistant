import { BackIcon } from "./icons";

interface Props {
  creator: string;
  tab?: "overview" | "emails";
  how: boolean;
}

/** Whose inbox this is, and the way around it. It stays on screen. */
export default function TopBar({ creator, tab, how }: Props) {
  const current = (on: boolean) => (on ? ("page" as const) : undefined);
  return (
    <header className="bar">
      <a className="bar-link bar-back" href="#">
        <BackIcon /> Creators
      </a>
      <p className="bar-name">{creator}'s inbox</p>
      <nav className="tabs" aria-label={`${creator}'s inbox`}>
        <a href="#overview" aria-current={current(tab === "overview")}>Overview</a>
        <a href="#emails" aria-current={current(tab === "emails")}>Emails</a>
      </nav>
      <a className="bar-link bar-how" href="#how-it-works" aria-current={current(how)}>
        How it works
      </a>
    </header>
  );
}
