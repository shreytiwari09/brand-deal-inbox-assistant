import { AttentionIcon, CheckFirstIcon, QuickIcon, RestIcon } from "./icons";
import type { Section } from "./types";

/** How each of the four sections looks, and what to do in it. Python decides which deals go where. */
export const SECTION_LOOK: Record<Section, { icon: () => React.JSX.Element; todo: string }> = {
  attention: { icon: AttentionIcon, todo: "Reply to these first." },
  check: { icon: CheckFirstIcon, todo: "Check the sender before you answer." },
  quick: { icon: QuickIcon, todo: "A short answer closes these." },
  none: { icon: RestIcon, todo: "Don't reply to these. Report the likely scams." },
};
