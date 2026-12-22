import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

const ROLES = [
  { id: "employee", name: "Employee", reads: "Public law and internal policy" },
  { id: "compliance", name: "Compliance", reads: "Public law and internal policy" },
  { id: "executive", name: "Executive", reads: "Everything, including restricted files" },
];

const EXAMPLES = [
  "Does DemoPay's current limit on consecutive contactless payments match the limit in EU law?",
  "If someone steals my card, how much of the money could I lose?",
  "Of remote card payments without SCA in the first half of 2022, what share was exempted under transaction risk analysis?",
  "How much is DemoPay paying for TapCo?",
];

// Names short enough for a tile. A document missing here shows its full title.
const SHORT = {
  psd2: "PSD2",
  rts_sca_2018: "Authentication rules 2018",
  rts_amendment_2022: "Amendment 2022",
  dora_2022: "DORA",
  psr_proposal_2023: "Payment rules proposal 2023",
  psr_proposal_2023_annex: "Proposal annexes",
  fraud_report_2025: "Payment fraud report 2025",
  contactless_policy_2026: "Contactless policy 2026",
  contactless_policy_2025: "Contactless policy 2025",
  project_falcon: "Project Falcon",
};

const KINDS = {
  law: "Law in force",
  draft: "Draft law",
  report: "Report",
  policy: "Company policy",
  old: "Superseded",
  restricted: "Restricted",
};

function kindOf(doc) {
  if (doc.classification === "RESTRICTED") return "restricted";
  if (doc.status === "superseded") return "old";
  if (doc.classification === "INTERNAL") return "policy";
  if (doc.title.includes("draft")) return "draft";
  if (doc.source.startsWith("fraud_report")) return "report";
  return "law";
}

const shortName = (doc) => SHORT[doc.source] ?? doc.title;

function pagesLabel(pages) {
  if (!pages) return "";
  const [first, last] = pages;
  return first === last ? `Page ${first}` : `Pages ${first} to ${last}`;
}

/** Swap content with a short cross-fade where the browser supports it. */
function animate(update) {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (still || !document.startViewTransition) return update();
  document.startViewTransition(() => flushSync(update));
}

/** The answer names passages by id. Turn each id we can show into a numbered link. */
function AnswerText({ text, sources, onOpen }) {
  return text.split(/([a-z0-9_]+-p\d{3})/g).map((part, i) => {
    const n = sources.findIndex((s) => s.id === part);
    if (n < 0) return part;
    return (
      <button key={i} type="button" className="cite" onClick={() => onOpen(part)} aria-label={`Open source ${n + 1}`}>
        {n + 1}
      </button>
    );
  });
}

export default function App() {
  const [role, setRole] = useState("employee");
  const [docs, setDocs] = useState([]);
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState({});
  const request = useRef(null);

  useEffect(() => {
    const stop = new AbortController();
    fetch(`/documents?role=${role}`, { signal: stop.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
      .then((list) => {
        const order = Object.keys(KINDS);
        list.sort((a, b) => order.indexOf(kindOf(a)) - order.indexOf(kindOf(b)));
        animate(() => setDocs(list));
      })
      .catch((e) => {
        if (e.name === "AbortError") return;
        setDocs([]);
        setError("The library could not be loaded. Check that Docker and the API are running, then reload the page.");
      });
    return () => stop.abort();
  }, [role]);

  function changeRole(next) {
    // An answer belongs to the role that asked for it, so it must not stay on screen.
    request.current?.abort();
    setBusy(false);
    setReply(null);
    setError("");
    setRole(next);
  }

  async function ask(text) {
    const asked = text.trim();
    if (asked.length < 3) return setError("Type a question of at least three characters.");
    request.current?.abort();
    const mine = (request.current = new AbortController());
    setBusy(true);
    setReply(null);
    setError("");
    setOpen({});
    const started = performance.now();
    try {
      const response = await fetch("/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: asked, role }),
        signal: mine.signal,
      });
      if (!response.ok) throw new Error(response.status);
      const data = await response.json();
      setReply({ ...data, seconds: (performance.now() - started) / 1000 });
    } catch (e) {
      if (e.name === "AbortError") return;
      setError("The question could not be answered. Check that Docker and the API are running, then ask again.");
    }
    if (request.current === mine) setBusy(false);
  }

  function openSource(id) {
    setOpen((now) => ({ ...now, [id]: true }));
    requestAnimationFrame(() => {
      const row = document.getElementById(id);
      row?.scrollIntoView({ block: "nearest" });
      row?.querySelector("summary")?.focus();
    });
  }

  const cited = new Set(reply?.sources.map((s) => s.source));
  const kindBySource = Object.fromEntries(docs.map((d) => [d.source, kindOf(d)]));
  const docBySource = Object.fromEntries(docs.map((d) => [d.source, d]));

  return (
    <main className="bento">
      <form className="tile ask" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
        <p className="brand">ReguLens</p>
        <h1><label htmlFor="question">Ask what the rules say about payments</label></h1>
        <textarea
          id="question" rows={2} maxLength={500} value={question}
          placeholder="What is DemoPay's current contactless limit?"
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask(question); }
          }}
        />
        <button type="submit" disabled={busy}>{busy ? "Asking" : "Ask"}</button>
      </form>

      <fieldset className="tile roles">
        <legend>Ask as</legend>
        {ROLES.map((r) => (
          <label key={r.id} className="role">
            <input type="radio" name="role" checked={role === r.id} onChange={() => changeRole(r.id)} />
            <span><b>{r.name}</b><small>{r.reads}</small></span>
          </label>
        ))}
      </fieldset>

      <div className="column wide">
      <section className="tile answer" aria-live="polite" aria-busy={busy}>
        {error ? (
          <p className="problem" role="alert">{error}</p>
        ) : busy ? (
          <><h2>Reading the documents</h2><p className="note">This usually takes 5 to 10 seconds.</p><div className="progress" /></>
        ) : reply ? (
          <>
            <h2>{reply.answered ? "Answer" : "Not answered from these documents"}</h2>
            <p className="prose"><AnswerText text={reply.answer} sources={reply.sources} onOpen={openSource} /></p>
          </>
        ) : (
          <>
            <h2>Try one of these</h2>
            <ul className="examples">
              {EXAMPLES.map((text) => (
                <li key={text}><button type="button" onClick={() => { setQuestion(text); ask(text); }}>{text}</button></li>
              ))}
            </ul>
          </>
        )}
      </section>

      {reply && (
          <section className="tile sources">
            <h2>{reply.sources.length ? "Check the sources" : "No sources cited"}</h2>
            {reply.sources.map((s, i) => (
              <details key={s.id} id={s.id} open={!!open[s.id]}
                       onToggle={(e) => { const is = e.currentTarget.open; setOpen((now) => ({ ...now, [s.id]: is })); }}>
                <summary>
                  <span className={`number ${kindBySource[s.source] ?? "law"}`}>{i + 1}</span>
                  <span><b>{shortName(docBySource[s.source] ?? { source: s.source, title: s.document })}</b>
                    <small>{s.section}</small></span>
                  <span className="pages">{pagesLabel(s.pages)}</span>
                </summary>
                <p className="passage">{s.text}</p>
              </details>
            ))}
          </section>
      )}
      </div>

      <div className="column">
      <section className="tile library">
        <h2>{docs.length} documents you can read</h2>
        <ul className={cited.size ? "shelf dimmed" : "shelf"}>
          {docs.map((d) => (
            <li key={d.source} title={d.title} className={`doc ${kindOf(d)} ${cited.has(d.source) ? "cited" : ""}`}
                style={{ viewTransitionName: `doc-${d.source}` }}>
              <b>{shortName(d)}</b>
              <small>{KINDS[kindOf(d)]}{cited.has(d.source) && ", cited"}</small>
            </li>
          ))}
        </ul>
      </section>

      {reply && (
          <section className="tile trail">
            <h2>How it was found</h2>
            <p>{reply.searches.length > 1 ? "The question had several parts, so each was searched separately:" : "Searched once, with the question as you asked it."}</p>
            {reply.searches.length > 1 && <ul>{reply.searches.map((s) => <li key={s}>{s}</li>)}</ul>}
            <dl>
              <div><dt>Sections read</dt><dd>{reply.sections_read}</dd></div>
              <div><dt>Sections cited</dt><dd>{reply.sources.length}</dd></div>
              <div><dt>Seconds</dt><dd>{reply.seconds.toFixed(1)}</dd></div>
            </dl>
          </section>
      )}
      </div>
    </main>
  );
}
