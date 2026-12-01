import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { Trip } from "../types";
import { Banner, Skeleton } from "../components/ui";

export default function TripSetup() {
  const navigate = useNavigate();
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [name, setName] = useState("");
  const [days, setDays] = useState(3);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .listTrips()
      .then(setTrips)
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Could not load trips"),
      );
  }, []);

  const create = async () => {
    setBusy(true);
    try {
      const trip = await api.createTrip({
        name: name.trim(),
        origin: "Toronto",
        days,
      });
      navigate(`/trips/${trip.id}/people`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the trip");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="setup">
      <div className="setup-card card setup-new">
        <div className="card-pad">
          <span className="mark big" aria-hidden="true">
            ↗
          </span>
          <h1 className="h1" style={{ marginTop: 12 }}>
            A good trip starts together.
          </h1>
          <p className="sub" style={{ marginBottom: 18 }}>
            Find a place everyone can look forward to.
          </p>

          {error && (
            <Banner tone="bad" title="Something failed." note={error} />
          )}

          <label>
            Trip name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Summer 2027"
            />
          </label>
          <div style={{ marginTop: 12 }}>
            <label>
              Days
              <input
                type="number"
                min={1}
                value={days}
                onChange={(e) => setDays(Number(e.target.value) || 1)}
              />
            </label>
          </div>

          <button
            type="button"
            className="btn go"
            style={{ marginTop: 16, width: "100%" }}
            disabled={!name.trim() || busy}
            onClick={() => void create()}
          >
            {busy ? "Creating…" : "Create trip"}
          </button>
        </div>
      </div>

      <div className="setup-card card">
        <div className="card-pad">
          <h2>Your trips</h2>
          {trips === null ? (
            <div className="stack-8">
              <Skeleton w="60%" />
              <Skeleton w="45%" />
            </div>
          ) : trips.length === 0 ? (
            <p className="hint">None yet.</p>
          ) : (
            trips.map((t) => (
              <button
                key={t.id}
                type="button"
                className="triprow"
                onClick={() => navigate(`/trips/${t.id}/people`)}
              >
                <span className="nm">{t.name}</span>
                <span className="meta">
                  <span className="n">{t.days} days</span>
                </span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
