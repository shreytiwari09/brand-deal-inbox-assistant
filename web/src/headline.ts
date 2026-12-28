import type { Inbox } from "./types";

export const plural = (count: number, one: string, many: string) => (count === 1 ? one : many);

export function needLine(inbox: Inbox): string {
  const need = inbox.deals.filter((deal) => deal.section === "attention").length;
  return need === 0 ? "Nothing needs you today" : `${inbox.creator}, ${need} ${plural(need, "deal needs", "deals need")} you`;
}

/** What was found, in one line, from the real counts. */
export function foundLine(inbox: Inbox): string {
  const count = (id: string) => inbox.deals.filter((deal) => deal.section === id).length;
  const parts = inbox.sections.map((section) => `${section.title}: ${count(section.id)}.`);
  const scams = inbox.scam_emails;
  return `${inbox.emails_read} ${plural(inbox.emails_read, "email", "emails")}, ${inbox.deals.length} ${plural(inbox.deals.length, "deal", "deals")}. ${parts.join(" ")} ${scams} likely ${plural(scams, "scam", "scams")}.`;
}
