import { useEffect, useState } from "react";
import { fetchEvents, getApiErrorMessage } from "../api/client";
import EventCard from "../components/EventCard";
import StatusBanner from "../components/StatusBanner";

export default function Events() {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadEvents() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchEvents();
      setEvents(data);
    } catch (err) {
      setError(getApiErrorMessage(err, "Failed to load events."));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadEvents();
  }, []);

  return (
    <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
      <div className="mb-8">
        <p className="text-xs font-bold uppercase tracking-wider text-accent">
          Competitions
        </p>
        <h1 className="mt-1 text-3xl font-extrabold text-slate-900 sm:text-4xl">
          Events Lineup
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-600">
          Click an event name or button to view the registration form, team size limits, and rules.
        </p>
      </div>

      {loading && <StatusBanner type="loading" message="Loading events..." />}

      {!loading && error && (
        <StatusBanner type="error" message={error}>
          <button
            type="button"
            onClick={loadEvents}
            className="mt-2 text-xs font-semibold text-accent hover:underline"
          >
            Try again
          </button>
        </StatusBanner>
      )}

      {!loading && !error && events.length === 0 && (
        <StatusBanner
          type="warning"
          message="No events have been published yet. Add rows to the Events tab in Google Sheets or run seed_events.py."
        />
      )}

      {!loading && !error && events.length > 0 && (
        <div className="grid gap-6 md:grid-cols-2">
          {events.map((event) => (
            <EventCard key={event.event_id} event={event} />
          ))}
        </div>
      )}
    </div>
  );
}
