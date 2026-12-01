import { useEffect, useState } from "react";
import {
  BrowserRouter,
  Navigate,
  NavLink,
  Route,
  Routes,
  useNavigate,
  useParams,
} from "react-router-dom";

import ChatBot from "./components/ChatBot";
import DestinationDrawer from "./components/DestinationDrawer";
import { DialogProvider } from "./components/DialogProvider";
import { api } from "./api/client";
import { AppProvider, useApp } from "./state/AppState";
import Compare from "./views/Compare";
import Results from "./views/Results";
import People from "./views/People";
import Plan from "./views/Plan";
import Record from "./views/Record";
import TripSetup from "./views/TripSetup";

const TABS = [
  { to: "people", label: "Your group", step: "01" },
  { to: "compare", label: "Explore", step: "02" },
  { to: "results", label: "Group results", step: "03" },
  { to: "plan", label: "Trip plan", step: "04" },
];

function Boot() {
  return (
    <div className="boot">
      <span className="mark big" aria-hidden="true">
        ⌘
      </span>
    </div>
  );
}

function NotFound({ note }: { note?: string }) {
  const navigate = useNavigate();
  return (
    <div className="boot">
      <div className="card" style={{ maxWidth: 440 }}>
        <div className="empty">
          <span className="empty-mark" aria-hidden="true">
            ⌘
          </span>
          <p className="empty-title">That page doesn't exist</p>
          <p className="empty-note">
            {note ??
              "The address may be mistyped, or the trip may have been deleted."}
          </p>
          <button
            type="button"
            className="btn go"
            onClick={() => navigate("/")}
          >
            Back to your trips
          </button>
        </div>
      </div>
    </div>
  );
}

function TaskEntry() {
  const { taskId } = useParams();
  const [tripId, setTripId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const id = Number(taskId);
    if (!Number.isFinite(id) || id <= 0) {
      setError("That task link is not valid.");
      return;
    }
    api
      .taskTrip(id)
      .then((trip) => setTripId(trip.id))
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Could not open that task"),
      );
  }, [taskId]);

  if (error) return <NotFound note={error} />;
  if (tripId === null) return <Boot />;
  return <Navigate to={`/trips/${tripId}/compare?task=${taskId}`} replace />;
}

function TripShell() {
  const {
    tripId,
    bundle,
    recs,
    ready,
    error,
    clearError,
    actorId,
    setActorId,
    variant,
    setVariant,
    task,
  } = useApp();
  const navigate = useNavigate();
  const [picked, setPicked] = useState<string | null>(null);

  if (!ready || !bundle) return <Boot />;

  const paused = task && task.status === "completed";
  const recommendation = picked
    ? (recs.find((r) => r.destination.name === picked) ?? null)
    : null;

  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <header className="app">
        <div className="app-in">
          <button
            className="logo logo-button"
            onClick={() => navigate("/")}
            aria-label="GroupTrip, all trips"
          >
            <span className="mark" aria-hidden="true">
              ↗
            </span>
            <span>
              GroupTrip<small>{bundle.trip.name}</small>
            </span>
          </button>
          <nav className="tabs" aria-label="Trip steps">
            {TABS.map((tab) => (
              <NavLink key={tab.to} to={tab.to}>
                <span>{tab.step}</span>
                {tab.label}
              </NavLink>
            ))}
          </nav>
          <div className="push ctl">
            <label className="actor-control">
              Reviewing as
              <select
                aria-label="Reviewing as"
                value={actorId ?? ""}
                onChange={(e) => setActorId(Number(e.target.value))}
              >
                {!bundle.members.length && (
                  <option value="">Add a traveller</option>
                )}
                {bundle.members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </label>
            <details className="view-settings">
              <summary aria-label="View settings">•••</summary>
              <div className="settings-popover">
                <strong>Display options</strong>
                <div
                  className="seg"
                  role="group"
                  aria-label="Interface version"
                >
                  <button
                    type="button"
                    aria-pressed={variant === "plain"}
                    disabled={Boolean(task)}
                    onClick={() => setVariant("plain")}
                  >
                    Plain
                  </button>
                  <button
                    type="button"
                    aria-pressed={variant === "conflict"}
                    disabled={Boolean(task)}
                    onClick={() => setVariant("conflict")}
                  >
                    Conflict-aware
                  </button>
                </div>
                <NavLink to="record">Activity & study record →</NavLink>
                <button className="btn sm" onClick={() => navigate("/")}>
                  Switch trip
                </button>
              </div>
            </details>
          </div>
        </div>
      </header>

      <main id="main-content">
        {error && (
          <div role="alert" className="feedback error">
            {error}
            <button className="text-button" onClick={clearError}>
              Dismiss
            </button>
          </div>
        )}
        {paused && (
          <div className="banner banner-info" style={{ marginBottom: 14 }}>
            <div>
              <strong>This task is finished.</strong> Answers are still visible
              for review.
            </div>
          </div>
        )}

        <Routes>
          <Route index element={<Navigate to="people" replace />} />
          <Route path="compare" element={<Compare />} />
          <Route path="people" element={<People />} />
          <Route path="results" element={<Results onPick={setPicked} />} />
          <Route path="plan" element={<Plan />} />
          <Route path="record" element={<Record />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>

      <DestinationDrawer
        recommendation={recommendation}
        onClose={() => setPicked(null)}
      />

      <ChatBot destination={recommendation?.destination ?? null} />

      <span className="sr">Viewing trip {tripId ?? "unknown"}</span>
    </>
  );
}

function TripLayout() {
  const { tripId } = useParams();
  const id = Number(tripId);
  if (!Number.isFinite(id) || id <= 0) return <NotFound />;
  return (
    <AppProvider tripId={id} key={id}>
      <TripShell />
    </AppProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <DialogProvider>
        <Routes>
          <Route path="/" element={<TripSetup />} />
          <Route path="/task/:taskId" element={<TaskEntry />} />
          <Route path="/trips/:tripId/*" element={<TripLayout />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </DialogProvider>
    </BrowserRouter>
  );
}
