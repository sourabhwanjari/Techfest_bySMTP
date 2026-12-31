import { Link } from "react-router-dom";

function formatTeamSize(minSize, maxSize) {
  if (minSize === maxSize) {
    return minSize === 1 ? "Solo (1 member)" : `Team of ${minSize}`;
  }
  return `${minSize}–${maxSize} members`;
}

function formatFee(feeInr) {
  const fee = Number(feeInr || 0);
  return fee === 0 ? "Free" : `₹${fee} / team`;
}

export default function EventCard({ event }) {
  return (
    <article className="card flex h-full flex-col justify-between transition hover:border-accent/40 hover:shadow-md">
      <div>
        <div className="flex items-start justify-between gap-3">
          {event.registration_open ? (
            <Link
              to={`/register/${encodeURIComponent(event.event_id)}`}
              className="text-xl font-bold text-accent transition hover:underline"
            >
              {event.name}
            </Link>
          ) : (
            <h2 className="text-xl font-bold text-slate-800">{event.name}</h2>
          )}
          <div className="flex shrink-0 items-center gap-1.5">
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                Number(event.fee_inr || 0) === 0
                  ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                  : "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
              }`}
            >
              {formatFee(event.fee_inr)}
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                event.registration_open
                  ? "bg-blue-50 text-accent ring-1 ring-blue-200"
                  : "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
              }`}
            >
              {event.registration_open ? "Open" : "Closed"}
            </span>
          </div>
        </div>

        <p className="mt-3 text-sm leading-relaxed text-slate-600">
          {event.description}
        </p>

        <dl className="mt-5 grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
          <div>
            <dt className="text-slate-500">Team Size</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">
              {formatTeamSize(event.min_size, event.max_size)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Entry Fee</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">
              {formatFee(event.fee_inr)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Date & Time</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">
              {event.date || "TBA"} · {event.time || "TBA"}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Venue</dt>
            <dd className="mt-0.5 font-semibold text-slate-900">{event.venue || "TBA"}</dd>
          </div>
        </dl>

        {event.rules && (
          <div className="mt-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-accent">
              Rules
            </h3>
            <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-slate-600">
              {event.rules}
            </p>
          </div>
        )}
      </div>

      <div className="mt-6 pt-2">
        {event.registration_open ? (
          <Link
            to={`/register/${encodeURIComponent(event.event_id)}`}
            className="btn-primary w-full py-3"
          >
            Register for {event.name}
          </Link>
        ) : (
          <button type="button" disabled className="btn-secondary w-full py-3">
            Registration Closed
          </button>
        )}
      </div>
    </article>
  );
}
