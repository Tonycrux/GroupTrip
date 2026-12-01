import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useApp } from "../state/AppState";
import { useReview } from "../hooks/useReview";
import { useDialog } from "../components/DialogProvider";
import { Avatar, Chip } from "../components/ui";
import type {
  AvailabilityWindow,
  ConditionStatus,
  ConditionType,
  Member,
  Profile,
} from "../types";

const CITIES = [
  "Toronto",
  "Oshawa",
  "Ottawa",
  "Montreal",
  "Vancouver",
  "Calgary",
  "New York",
  "London",
  "Paris",
  "Tehran",
  "Singapore",
  "Kuala Lumpur",
];
const ICONS: Record<string, string> = {
  beach: "☀",
  nature: "♧",
  culture: "▦",
  food: "◒",
  history: "♜",
  shopping: "◇",
  nightlife: "☾",
  adventure: "△",
  hiking: "⛰",
  museums: "▥",
  relaxation: "≈",
};
export function dateLabel(value: string) {
  return new Date(`${value}T12:00:00`).toLocaleDateString("en-CA", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function PrefMap({ members, profiles }: { members: Member[]; profiles: Profile[] }) {
  const wants = (p?: Profile) => [...(p?.likes ?? []), ...(p?.climates ?? [])].map((x) => x.toLowerCase());
  const avoids = (p?: Profile) => (p?.dislikes ?? []).map((x) => x.toLowerCase());
  const topics = Array.from(new Set(profiles.flatMap((p) => [...wants(p), ...avoids(p)]))).sort();
  if (topics.length === 0) return null;
  return (
    <section className="card pmap-card" aria-label="Preference map">
      <h2 className="sec">Preference map</h2>
      <div className="pmap-scroll">
        <table className="pmap">
          <thead>
            <tr>
              <th>Topic</th>
              {members.map((m) => (
                <th key={m.id}>{m.name}</th>
              ))}
              <th>Group</th>
            </tr>
          </thead>
          <tbody>
            {topics.map((t) => {
              const stance = members.map((m) => {
                const p = profiles.find((x) => x.member_id === m.id);
                return wants(p).includes(t) ? "like" : avoids(p).includes(t) ? "dislike" : "none";
              });
              const likes = stance.filter((s) => s === "like").length;
              const dislikes = stance.filter((s) => s === "dislike").length;
              const cls = likes && dislikes ? "pm-clash" : likes > 1 ? "pm-share" : "";
              return (
                <tr key={t} className={cls}>
                  <td>
                    <b>{t}</b>
                  </td>
                  {stance.map((s, i) => (
                    <td key={members[i].id} className={s === "like" ? "pm-like" : s === "dislike" ? "pm-dis" : "pm-none"}>
                      <span aria-label={s === "none" ? "no preference" : s}>
                        {s === "like" ? "♥" : s === "dislike" ? "✕" : "·"}
                      </span>
                    </td>
                  ))}
                  <td>
                    {likes && dislikes ? (
                      <Chip tone="bad">Conflict</Chip>
                    ) : likes > 1 ? (
                      <Chip tone="good">Shared</Chip>
                    ) : (
                      <Chip>Mixed</Chip>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function People() {
  const {
    bundle,
    actorId,
    actor,
    setActorId,
    recs,
    tripId,
    reload,
    addCondition,
    setConditionStatus,
    conflict,
  } = useApp();
  const { status: review, refresh } = useReview();
  const { promptText } = useDialog();
  const profile = bundle?.profiles.find((p) => p.member_id === actorId);
  const [origin, setOrigin] = useState("");
  const [windows, setWindows] = useState<AvailabilityWindow[]>([
    { start: "", end: "" },
  ]);
  const [budget, setBudget] = useState("");
  const [travel, setTravel] = useState("");
  const [activities, setActivities] = useState<string[]>([]);
  const [climates, setClimates] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [condition, setCondition] = useState("");
  const [conditionType, setConditionType] = useState<ConditionType>("other");
  const [conditionStatus, setConditionStatusState] =
    useState<ConditionStatus>("flexible");
  // A successful save reloads the bundle; switching members explicitly loads their draft.
  useEffect(() => {
    setOrigin(profile?.origin ?? "");
    setWindows(
      profile?.availability.length
        ? profile.availability.map((w) => ({ ...w }))
        : [{ start: "", end: "" }],
    );
    setBudget(profile?.budget_max?.toString() ?? "");
    setTravel(profile?.travel_time_max_hours?.toString() ?? "");
    setActivities(profile?.activities ?? []);
    setClimates(profile?.climates ?? []);
    setMessage("");
    setError("");
  }, [actorId, profile?.member_id]); // preserve unfinished form inputs during a background reload

  if (!bundle) return null;
  const addPerson = async () => {
    const name = await promptText({
      title: "Who’s coming?",
      label: "Traveller’s name",
      placeholder: "e.g. Parand",
      confirmLabel: "Add traveller",
    });
    if (!name?.trim() || !tripId) return;
    try {
      const member = await api.addMember(tripId, {
        name: name.trim(),
        is_owner: !bundle.members.length,
      });
      await reload();
      setActorId(member.id);
      refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!actorId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.saveProfile(actorId, {
        origin: origin.trim(),
        availability: windows,
        budget_max: budget ? Number(budget) : null,
        travel_time_max_hours: travel ? Number(travel) : null,
        activities,
        climates,
      });
      await reload();
      refresh();
      setMessage(`${actor?.name}’s preferences saved.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const updateWindow = (index: number, field: "start" | "end", value: string) =>
    setWindows((old) =>
      old.map((w, i) => (i === index ? { ...w, [field]: value } : w)),
    );
  const allActivities = [
    ...new Set(recs.flatMap((r) => r.destination.activities)),
  ].sort();
  const allClimates = [...new Set(recs.map((r) => r.destination.climate))]
    .filter(Boolean)
    .sort();
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">01 / YOUR GROUP</p>
          <h1>A trip that works for everyone.</h1>
          <p className="sub">
            Add each traveller’s starting point, dates and a few favourites.
          </p>
        </div>
        <button className="btn" onClick={() => void addPerson()}>
          ＋ Add traveller
        </button>
      </div>
      {error && (
        <div className="feedback error" role="alert">
          {error}
        </div>
      )}
      <div className="member-picker" aria-label="Choose a traveller to edit">
        {bundle.members.map((m) => {
          const p = bundle.profiles.find((p) => p.member_id === m.id);
          const done = Boolean(p?.origin?.trim() && p.availability.length);
          return (
            <button
              className={`member-pill${actorId === m.id ? " selected" : ""}`}
              key={m.id}
              onClick={() => setActorId(m.id)}
              aria-pressed={actorId === m.id}
            >
              <Avatar member={m} />
              <span>
                <strong>{m.name}</strong>
                <small>{done ? `✓ ${p?.origin}` : "Add trip details"}</small>
              </span>
            </button>
          );
        })}
      </div>
      {!bundle.members.length ? (
        <div className="welcome-panel">
          <span className="welcome-icon" aria-hidden="true">
            ♧
          </span>
          <h2>Good trips start with good company.</h2>
          <p>Add your first traveller to get started.</p>
          <button className="btn go" onClick={() => void addPerson()}>
            Add a traveller
          </button>
        </div>
      ) : (
        actor && (
          <div className="preferences-layout">
            <form
              className="preferences-form"
              onSubmit={(e) => void save(e)}
              key={actorId}
            >
              <div className="section-heading">
                <Avatar member={actor} size="lg" />
                <div>
                  <h2>{actor.name}’s trip</h2>
                  <p className="sub">Your preferences stay yours.</p>
                </div>
              </div>
              <div className="form-section">
                <label htmlFor="departure">
                  Where are you starting from?{" "}
                  <span className="required">Required</span>
                </label>
                <input
                  id="departure"
                  list="departure-cities"
                  value={origin}
                  onChange={(e) => setOrigin(e.target.value)}
                  required
                  maxLength={120}
                  placeholder="Your departure city"
                  autoComplete="address-level2"
                />
                <datalist id="departure-cities">
                  {CITIES.map((c) => (
                    <option key={c} value={c} />
                  ))}
                </datalist>
                <p className="hint">
                  Each person can leave from a different city.
                </p>
              </div>
              <div className="form-section">
                <h3>
                  When are you available?{" "}
                  <span className="required">Required</span>
                </h3>
                {windows.map((w, i) => (
                  <div className="date-window" key={i}>
                    <label>
                      From
                      <input
                        type="date"
                        required
                        aria-label={`Available from, window ${i + 1}`}
                        value={w.start}
                        onChange={(e) =>
                          updateWindow(i, "start", e.target.value)
                        }
                      />
                    </label>
                    <label>
                      Until
                      <input
                        type="date"
                        required
                        aria-label={`Available until, window ${i + 1}`}
                        min={w.start || undefined}
                        value={w.end}
                        onChange={(e) => updateWindow(i, "end", e.target.value)}
                      />
                    </label>
                    {windows.length > 1 && (
                      <button
                        type="button"
                        className="icon-button"
                        aria-label={`Remove date window ${i + 1}`}
                        onClick={() =>
                          setWindows(windows.filter((_, j) => i !== j))
                        }
                      >
                        ×
                      </button>
                    )}
                  </div>
                ))}
                <button
                  type="button"
                  className="text-button"
                  onClick={() =>
                    setWindows([...windows, { start: "", end: "" }])
                  }
                >
                  ＋ Add another date window
                </button>
              </div>
              <div className="form-section">
                <div className="form-grid">
                  <label>
                    Budget per person (USD)
                    <input
                      type="number"
                      min="1"
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                      placeholder="e.g. 900"
                    />
                  </label>
                  <label>
                    Maximum travel time (hours)
                    <input
                      type="number"
                      min="1"
                      step="0.5"
                      value={travel}
                      onChange={(e) => setTravel(e.target.value)}
                      placeholder="e.g. 10"
                    />
                  </label>
                </div>
                <p className="hint">
                  Optional. Destination costs are demo estimates, excluding
                  flights.
                </p>
              </div>
              <div className="form-section">
                <h3>What sounds like your kind of trip?</h3>
                <p className="hint">Pick a few. You can change these later.</p>
                <div className="interest-options">
                  {allActivities.map((a) => (
                    <button
                      type="button"
                      key={a}
                      className={`interest-chip${activities.includes(a) ? " chosen" : ""}`}
                      aria-pressed={activities.includes(a)}
                      onClick={() =>
                        setActivities(
                          activities.includes(a)
                            ? activities.filter((x) => x !== a)
                            : [...activities, a],
                        )
                      }
                    >
                      <span aria-hidden="true">{ICONS[a] ?? "◇"}</span>
                      {a}
                    </button>
                  ))}
                </div>
              </div>
              <details className="advanced">
                <summary>Climate & personal limits</summary>
                <h3>Preferred climate</h3>
                <div className="interest-options">
                  {allClimates.map((c) => (
                    <button
                      type="button"
                      key={c}
                      className={`interest-chip${climates.includes(c) ? " chosen" : ""}`}
                      aria-pressed={climates.includes(c)}
                      onClick={() =>
                        setClimates(
                          climates.includes(c)
                            ? climates.filter((x) => x !== c)
                            : [...climates, c],
                        )
                      }
                    >
                      {c}
                    </button>
                  ))}
                </div>
                <h3>Personal limits</h3>
                {bundle.conditions
                  .filter((c) => c.member_id === actorId)
                  .map((c) => (
                    <div className="limit-row" key={c.id}>
                      <span>{c.text}</span>
                      <button
                        type="button"
                        className="btn sm"
                        onClick={() =>
                          void setConditionStatus(
                            c.id,
                            c.status === "fixed" ? "flexible" : "fixed",
                          )
                        }
                      >
                        {c.status === "fixed" ? "Fixed" : "Flexible"}
                      </button>
                    </div>
                  ))}
                <label>
                  Your limit
                  <input
                    value={condition}
                    onChange={(e) => setCondition(e.target.value)}
                    placeholder="e.g. I need a relaxed itinerary"
                  />
                </label>
                <div className="hstack">
                  <label>
                    Type
                    <select
                      value={conditionType}
                      onChange={(e) =>
                        setConditionType(e.target.value as ConditionType)
                      }
                    >
                      {[
                        "budget",
                        "climate",
                        "activity",
                        "travel_time",
                        "other",
                      ].map((t) => (
                        <option key={t} value={t}>
                          {t.replace(/_/g, " ")}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Flexibility
                    <select
                      value={conditionStatus}
                      onChange={(e) =>
                        setConditionStatusState(
                          e.target.value as ConditionStatus,
                        )
                      }
                    >
                      <option value="flexible">Flexible</option>
                      <option value="fixed">Fixed</option>
                    </select>
                  </label>
                  <button
                    type="button"
                    className="btn"
                    disabled={!condition.trim()}
                    onClick={async () => {
                      await addCondition({
                        text: condition.trim(),
                        type: conditionType,
                        status: conditionStatus,
                      });
                      setCondition("");
                    }}
                  >
                    Add limit
                  </button>
                </div>
              </details>
              <div className="save-bar">
                <button className="btn go" type="submit" disabled={busy}>
                  {busy ? "Saving…" : "Save my preferences"}
                </button>
                <span role="status">{message}</span>
              </div>
            </form>
            <aside className="group-summary">
              <div className="summary-illustration" aria-hidden="true">
                <span>✈</span>
                <div>
                  Find your
                  <br />
                  <strong>common ground.</strong>
                </div>
              </div>
              <div className="summary-content">
                <p className="eyebrow">THE GROUP AT A GLANCE</p>
                <h2>{bundle.trip.days} days, together.</h2>
                {bundle.members.map((m) => {
                  const p = bundle.profiles.find((p) => p.member_id === m.id);
                  return (
                    <div className="summary-member" key={m.id}>
                      <Avatar member={m} />
                      <div>
                        <strong>{m.name}</strong>
                        <small>{p?.origin || "Departure city needed"}</small>
                      </div>
                      <span
                        aria-label={
                          p?.availability.length
                            ? "Dates added"
                            : "Dates needed"
                        }
                      >
                        {p?.availability.length ? "✓" : "…"}
                      </span>
                    </div>
                  );
                })}
                <div className="shared-dates">
                  <h3>Dates that work for everyone</h3>
                  {review?.common_windows.length ? (
                    review.common_windows.map((w, i) => (
                      <p key={i}>
                        {dateLabel(w.start)} – {dateLabel(w.end)}
                      </p>
                    ))
                  ) : (
                    <p className="hint">
                      {review?.missing_members.length
                        ? "Waiting for everyone’s dates and departure city."
                        : "No shared window yet. Try adjusting your dates."}
                    </p>
                  )}
                </div>
                <Link
                  className={`btn go full${!review?.profiles_ready ? " disabled-link" : ""}`}
                  aria-disabled={!review?.profiles_ready}
                  to="../compare"
                  onClick={(e) => {
                    if (!review?.profiles_ready) e.preventDefault();
                  }}
                >
                  Explore destinations →
                </Link>
              </div>
            </aside>
          </div>
        )
      )}
      {conflict && <PrefMap members={bundle.members} profiles={bundle.profiles} />}
    </>
  );
}
