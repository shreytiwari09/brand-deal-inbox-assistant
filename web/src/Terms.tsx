import Note from "./Note";
import type { Finding } from "./types";

interface Props {
  facts: Finding[];
  selected: string | null;
  onShow: (id: string, byKeyboard: boolean) => void;
}

/** What they're offering. Each fact arrives as "Name: value". */
export default function Terms({ facts, selected, onShow }: Props) {
  return (
    <ul className="terms" aria-label="What they're offering">
      {facts.map((finding) => {
        const split = finding.text.indexOf(": ");
        const [name, value] = split > 0 ? [finding.text.slice(0, split), finding.text.slice(split + 2)] : ["", finding.text];
        return (
          <li key={finding.id} className={value.length > 24 ? "long" : undefined}>
            <Note finding={finding} selected={selected} onShow={onShow}>
              {name && <span className="term-name">{name}</span>}
              <span className="term-value">{value}</span>
            </Note>
          </li>
        );
      })}
    </ul>
  );
}
