import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { fetchEvents, fetchPaymentConfig, getApiErrorMessage } from "../api/client";
import EventRegistrationForm from "../components/EventRegistrationForm";
import StatusBanner from "../components/StatusBanner";
import Events from "./Events";

export default function Register() {
  const { eventSlug } = useParams();

  const [events, setEvents] = useState([]);
  const [paymentConfig, setPaymentConfig] = useState({ payment_mode: "razorpay" });
  const [loading, setLoading] = useState(Boolean(eventSlug));
  const [error, setError] = useState("");

  useEffect(() => {
    if (!eventSlug) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const [evList, payCfg] = await Promise.all([
          fetchEvents(),
          fetchPaymentConfig().catch(() => ({ payment_mode: "razorpay" })),
        ]);
        if (!active) return;
        setEvents(evList);
        setPaymentConfig(payCfg);
      } catch (err) {
        if (!active) return;
        setError(getApiErrorMessage(err, "Could not load event registration form."));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [eventSlug]);

  // Visiting /register without an event slug opens the event list first!
  if (!eventSlug) {
    return <Events />;
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-12 sm:px-6">
        <StatusBanner type="loading" message="Loading registration form..." />
      </div>
    );
  }

  if (error) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-12 sm:px-6">
        <StatusBanner type="error" message={error} />
      </div>
    );
  }

  const selectedEvent = events.find((e) => e.event_id === eventSlug);

  if (!selectedEvent) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-12 sm:px-6">
        <div className="card space-y-4 text-center">
          <h1 className="text-2xl font-bold text-slate-900">Event not found</h1>
          <p className="text-sm text-slate-600">
            Pick one of our open events below to open its registration form.
          </p>
          <Link to="/events" className="btn-primary">
            View All Events
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
      <div className="mb-6">
        <Link to="/events" className="text-xs font-semibold text-accent hover:underline">
          ← Back to all events
        </Link>
        <h1 className="mt-2 text-3xl font-extrabold text-slate-900 sm:text-4xl">
          {selectedEvent.name}
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          {selectedEvent.date} · {selectedEvent.time} · {selectedEvent.venue} ·{" "}
          <strong className="text-accent">
            {Number(selectedEvent.fee_inr || 0) === 0
              ? "Free Entry"
              : `₹${selectedEvent.fee_inr} per team`}
          </strong>
        </p>
      </div>

      {!selectedEvent.registration_open ? (
        <StatusBanner
          type="warning"
          message={`Registration is currently closed for ${selectedEvent.name}.`}
        />
      ) : (
        <EventRegistrationForm
          key={selectedEvent.event_id}
          event={selectedEvent}
          paymentConfig={paymentConfig}
        />
      )}
    </div>
  );
}
