// The contract of inbox.json, which Python writes. The page only displays it.
export type Section = "attention" | "check" | "quick" | "none";
export type Kind = "problem" | "warning" | "unknown" | "good" | "fact";

export interface Finding {
  id: string;
  kind: Kind;
  text: string;
  quoted: boolean; // its words are marked in an email
}

export interface Part {
  text: string;
  findings: string[]; // joined in order, parts give the full text
}

export interface Email {
  id: string;
  from: string;
  date: string;
  subject: Part[];
  body: Part[];
}

export interface Deal {
  id: string;
  section: Section;
  title: string;
  category: string;
  work: string | null;
  pay: string | null;
  pay_change: string | null;
  due: string | null;
  step: "accept" | "negotiate" | "ask_for_details" | "decline" | "ignore" | "report";
  action: string;
  your_call: boolean;
  trust: "no_warning" | "check_first" | "dont_reply" | null;
  trust_text: string | null;
  passed: number | null; // of 5 checks; null when there is no offer to check
  why: string | null;
  findings: Finding[];
  emails: Email[];
  draft: string | null;
  unread: boolean;
}

export interface Profile {
  name: string;
  niche: string;
  audience: { platform: string; handle: string; size: string }[];
  rates: { name: string; price: string }[];
  rules: string[];
  exclusivity: { brand: string; category: string; until: string; terms: string }[];
  usage: string;
}

export interface Inbox {
  profile: Profile;
  arrivals: { deal: string; subject: string }[]; // every email, oldest first
  creator: string;
  today: string;
  emails_read: number;
  scam_emails: number;
  sections: { id: Section; title: string }[];
  deals: Deal[];
}
