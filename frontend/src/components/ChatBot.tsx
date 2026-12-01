import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "../api/client";
import type { ChatTurn } from "../api/client";
import { useApp } from "../state/AppState";

type Message = ChatTurn & { failed?: boolean };

const GENERAL = [
  "Which destinations have beaches under $700?",
  "Somewhere warm within 8 hours?",
  "Where can we go for adventure?",
];

const GROUP = [
  "Who is least happy with the top pick, and why?",
  "Where does the group disagree most?",
  "Why is the top destination ranked first?",
];

export default function ChatBot({ destination }: { destination: { id: number; name: string } | null }) {
  const { tripId, conflict, strategy } = useApp();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, busy]);
  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  const suggestions = destination
    ? conflict
      ? [`Why do people score ${destination.name} differently?`, "What's the biggest conflict here?",
         `What activities are there in ${destination.name}?`]
      : [`What activities are there in ${destination.name}?`, "What's free to do here?", "What's the weather like?"]
    : conflict
      ? GROUP
      : GENERAL;

  const send = async (message: string) => {
    const q = message.trim();
    if (!q || busy || tripId === null) return;
    const history = messages.filter((m) => !m.failed).slice(-6).map(({ role, text }) => ({ role, text }));
    setMessages((m) => [...m, { role: "user", text: q }]);
    setText("");
    setBusy(true);
    try {
      const r = await api.llmChat(tripId, {
        message: q,
        history,
        destination_id: destination?.id ?? null,
        conflict_aware: conflict,
        strategy,
      });
      setMessages((m) => [...m, { role: "assistant", text: r.answer, failed: r.source === "none" }]);
    } catch {
      setMessages((m) => [
        ...m,
        { role: "assistant", text: "Something went wrong. Please try again.", failed: true },
      ]);
    } finally {
      setBusy(false);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send(text);
  };

  if (!open) {
    return (
      <button type="button" className="chat-fab" onClick={() => setOpen(true)} aria-label="Ask about destinations">
        <span aria-hidden="true">✦</span> Ask
      </button>
    );
  }

  return (
    <section className="chat" role="dialog" aria-label="Ask about destinations">
      <header className="chat-head">
        <div>
          <b>{conflict ? "Ask about the group’s choices" : "Ask about destinations"}</b>
          <span className="hint">{destination ? `Viewing ${destination.name}` : "Answers come from the trip data only"}</span>
        </div>
        <button type="button" className="chat-x" onClick={() => setOpen(false)} aria-label="Close chat">
          ✕
        </button>
      </header>

      <div className="chat-body" aria-live="polite">
        {messages.length === 0 && (
          <div className="chat-empty">
            <p className="hint">
              {conflict
                ? "Ask why a score is low, where the group disagrees, or about any destination."
                : "Ask where a place is, what you can do there, costs, weather or opening hours."}
            </p>
            {suggestions.map((s) => (
              <button type="button" key={s} className="chat-suggest" onClick={() => void send(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
        {messages.map((m, i) => (
          <p key={i} className={`chat-msg ${m.role}${m.failed ? " failed" : ""}`}>
            {m.text}
          </p>
        ))}
        {busy && (
          <p className="chat-msg assistant typing" role="status">
            Looking that up…
          </p>
        )}
        <div ref={endRef} />
      </div>

      <form className="chat-form" onSubmit={submit}>
        <label className="sr" htmlFor="chat-input">
          Your question
        </label>
        <input
          id="chat-input"
          ref={inputRef}
          value={text}
          maxLength={500}
          onChange={(e) => setText(e.target.value)}
          placeholder={destination ? `Ask about ${destination.name}…` : "Ask about any destination…"}
          disabled={busy}
        />
        <button type="submit" className="btn go" disabled={busy || text.trim().length < 2}>
          Send
        </button>
      </form>
    </section>
  );
}
