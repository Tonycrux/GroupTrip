import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { Trip } from "../types";
import { Banner, Skeleton } from "../components/ui";

const DEMO = [
  {
    name: "Priya",
    profile: { budget_max: 900, climates: ["tropical", "warm"], activities: ["beach", "food"], travel_time_max_hours: 8, likes: ["beach"], dislikes: ["nightlife"] },
    limits: [
      { text: "No more than $900 pp", type: "budget", status: "fixed" },
      { text: "Nothing over 8h flying", type: "travel_time", status: "fixed" },
    ],
  },
  {
    name: "Marcus",
    profile: { budget_max: 2200, climates: ["temperate", "continental", "mild"], activities: ["culture", "history", "nature"], travel_time_max_hours: 20, likes: ["culture"], dislikes: ["beach"] },
    limits: [],
  },
  {
    name: "Dani",
    profile: { budget_max: 1600, climates: ["warm", "mild", "tropical"], activities: ["nature", "food", "wellness"], travel_time_max_hours: 14, likes: ["nature"], dislikes: ["nightlife"] },
    limits: [{ text: "Nothing over 14h flying", type: "travel_time", status: "fixed" }],
  },
  {
    name: "Sam",
    profile: { budget_max: 3000, climates: [], activities: ["nightlife", "food", "shopping"], travel_time_max_hours: 24, likes: ["nightlife"], dislikes: ["hiking"] },
    limits: [],
  },
];

export default function TripSetup() {
  const navigate = useNavigate();
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [name, setName] = useState("");
  const [origin, setOrigin] = useState("Toronto");
  const [days, setDays] = useState(3);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .listTrips()
      .then(setTrips)
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load trips"));
  }, []);

  const create = async () => {
    setBusy(true);
    try {
      const trip = await api.createTrip({ name: name.trim(), origin: origin.trim(), days });
      navigate(`/trips/${trip.id}/compare`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the trip");
    } finally {
      setBusy(false);
    }
  };

  const createDemo = async () => {
    setBusy(true);
    try {
      const stamp = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      const trip = await api.createTrip({ name: `Demo group ${stamp}`, origin: "Toronto", days: 3 });
      for (const [i, p] of DEMO.entries()) {
        const m = await api.addMember(trip.id, { name: p.name, is_owner: i === 0 });
        await api.saveProfile(m.id, p.profile);
        for (const l of p.limits) {
          await api.createCondition(trip.id, { member_id: m.id, ...l });
        }
      }
      navigate(`/trips/${trip.id}/compare`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not build the demo group");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="land">
      <section className="land-hero">
        <span className="mark big" aria-hidden="true">⌘</span>
        <h1>Plan a trip together without losing anyone's limits.</h1>
        <p>Everyone keeps their own preferences. The group score is only ever a summary.</p>
        <div className="feat"><i>1</i><span><b>See the clash.</b> Where the group agrees, and where it splits.</span></div>
        <div className="feat"><i>2</i><span><b>React privately first.</b> No one sees the scores until everyone has answered.</span></div>
        <div className="feat"><i>3</i><span><b>Stay in control.</b> The AI suggests and explains. You confirm.</span></div>
      </section>

      <div className="land-col">
        <div className="card">
          <div className="card-pad">
            <h3 className="sec">Start a trip</h3>
            {error && <Banner tone="bad" title="Something failed." note={error} />}

            <label>
              Trip name
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Summer 2027" />
            </label>
            <div className="form-grid" style={{ marginTop: 12 }}>
              <label>
                From
                <input value={origin} onChange={(e) => setOrigin(e.target.value)} placeholder="Toronto" />
              </label>
              <label>
                Days
                <input type="number" min={1} value={days} onChange={(e) => setDays(Number(e.target.value) || 1)} />
              </label>
            </div>

            <button
              type="button"
              className="btn go"
              style={{ marginTop: 16, width: "100%" }}
              disabled={!name.trim() || busy}
              onClick={() => void create()}
            >
              {busy ? "Working…" : "Create trip"}
            </button>
            <button type="button" className="btn demo-btn" disabled={busy} onClick={() => void createDemo()}>
              Load demo group (4 travellers)
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-pad">
            <h3 className="sec">Existing trips</h3>
            {trips === null ? (
              <div className="stack-8">
                <Skeleton w="60%" />
                <Skeleton w="45%" />
              </div>
            ) : trips.length === 0 ? (
              <p className="hint">None yet.</p>
            ) : (
              trips.map((t) => (
                <button key={t.id} type="button" className="triprow" onClick={() => navigate(`/trips/${t.id}/compare`)}>
                  <span className="nm">{t.name}</span>
                  <span className="meta">
                    <span>{t.origin}</span>
                    <span>·</span>
                    <span className="n">{t.days} days</span>
                  </span>
                </button>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}