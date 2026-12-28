import { useState, type FormEvent } from "react";
import { longDate } from "./format";
import { MAX_CHARS, MAX_EMAILS, MOCK_EMAILS, SAMPLE_EMAILS, type Workspace } from "./workspace";

// "name@brand.com" or "Asha <asha@brand.com>"
const SENDER = /^(?:[^<>]*<[^\s<>]+@[^\s<>]+\.[^\s<>]+>|[^\s<>]+@[^\s<>]+\.[^\s<>]+)$/;

const blank = (date: string) => ({ from: "", subject: "", body: "", date });

/** The emails waiting to be assessed. Read them, remove them, add your own. */
export default function InboxEditor({ space, locked }: { space: Workspace; locked: boolean }) {
  const { emails, details } = space;
  const [form, setForm] = useState<ReturnType<typeof blank> | null>(null);
  const [problem, setProblem] = useState("");
  const [said, setSaid] = useState("");
  const full = emails.length >= MAX_EMAILS;
  const fullNote = `The inbox holds ${MAX_EMAILS} emails at most. Remove one to add another.`;
  const newest = [...emails].sort((a, b) => Date.parse(b.received_at) - Date.parse(a.received_at));
  const nextId = () => {
    let n = 1;
    while (emails.some((email) => email.id === `V-${n}`)) n++;
    return `V-${n}`;
  };
  const mocks = MOCK_EMAILS.filter((mock) => !emails.some((e) => e.subject === mock.subject && e.body === mock.body));

  const add = (event: FormEvent) => {
    event.preventDefault();
    const { from, subject, body, date } = form!;
    const wrong = full ? fullNote
      : !SENDER.test(from.trim()) || from.length > 200 ? "Add who it is from, like Asha <asha@brand.com>."
      : !body.trim() ? "Write the message."
      : body.length > MAX_CHARS ? `The message is too long. Keep it under ${MAX_CHARS.toLocaleString("en-IN")} characters.`
      : subject.length > 200 ? "Keep the subject under 200 characters."
      : !date ? "Choose a date." : "";
    setProblem(wrong);
    if (wrong) return;
    space.setEmails([...emails, {
      id: nextId(), from: from.trim(), subject: subject.trim(), body, received_at: `${date}T12:00:00+05:30`,
    }]);
    setSaid("Email added.");
    setForm(null);
  };
  const field = (name: "from" | "subject" | "body" | "date") => ({
    id: `email-${name}`,
    value: form![name],
    onChange: (event: { target: { value: string } }) => setForm({ ...form!, [name]: event.target.value }),
  });

  return (
    <section className="inbox" aria-labelledby="inbox-heading">
      <h2 id="inbox-heading">In the inbox</h2>
      <p className="sr-only" aria-live="polite">{said}</p>

      {!locked && (
        <div className="add">
          <div className="actions">
            <button type="button" className="secondary" aria-expanded={form !== null}
              onClick={() => { setProblem(""); setForm(form ? null : blank(details.today)); }}>
              Add an email
            </button>
            {emails.length > 0 && (
              <button type="button" className="secondary"
                onClick={() => { space.setEmails([]); setSaid("All the emails are removed."); }}>
                Remove all emails
              </button>
            )}
            {!space.sampleInbox && (
              <button type="button" className="secondary"
                onClick={() => { space.setEmails(SAMPLE_EMAILS); setSaid("The sample emails are back."); }}>
                Reset to the {SAMPLE_EMAILS.length} samples
              </button>
            )}
          </div>
          {form && (
            <form className="fields" onSubmit={add} noValidate>
              <label htmlFor="email-from">From</label>
              <input type="text" inputMode="email" autoComplete="off" {...field("from")} />
              <label htmlFor="email-subject">Subject</label>
              <input type="text" {...field("subject")} />
              <label htmlFor="email-body">Message</label>
              <textarea rows={6} {...field("body")} />
              <label htmlFor="email-date">Date it arrived</label>
              <input type="date" {...field("date")} />
              <p className="problem" role="alert">{problem}</p>
              <button type="submit" className="primary">Add to the inbox</button>
            </form>
          )}
          {mocks.length > 0 && (
            <details className="mocks">
              <summary>Add a ready-made test email</summary>
              {full && <p className="problem">{fullNote}</p>}
              <ul>
                {mocks.map((mock) => (
                  <li key={mock.id}>
                    <button type="button" className="secondary" disabled={full}
                      onClick={() => { space.setEmails([...emails, { ...mock, id: nextId() }]); setSaid("Email added."); }}>
                      Add "{mock.subject}"
                    </button>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}

      <ul className="waiting-list">
        {newest.map((email) => (
          <li key={email.id}>
            <details>
              <summary>
                <span className="w-subject">{email.subject || "(no subject)"}</span>
                <span className="w-from">{email.from}</span>
                <span className="w-date">{longDate(email.received_at)}</span>
              </summary>
              <p className="w-body">{email.body}</p>
              {!locked && (
                <button type="button" className="secondary"
                  onClick={() => { space.setEmails(emails.filter((e) => e.id !== email.id)); setSaid("Email removed."); }}>
                  Remove this email
                </button>
              )}
            </details>
          </li>
        ))}
      </ul>
      {emails.length === 0 && <p className="empty">No emails. Add one, or reset to the samples.</p>}
    </section>
  );
}
