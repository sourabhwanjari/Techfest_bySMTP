import { Link } from "react-router-dom";
import { EVENT_CONFIG } from "../config/eventConfig";

export default function Home() {
  return (
    <div>
      {/* Hero section */}
      <section className="hero-grid border-b border-border">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 sm:py-24">
          <div className="max-w-3xl">
            <p className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-accent-soft px-3.5 py-1 text-xs font-bold uppercase tracking-wider text-accent">
              <span className="h-2 w-2 rounded-full bg-accent" />
              {EVENT_CONFIG.collegeName}
            </p>

            <h1 className="mt-5 text-4xl font-extrabold tracking-tight text-accent sm:text-6xl">
              {EVENT_CONFIG.festName}
            </h1>
            <p className="mt-3 text-lg font-semibold text-brandMaroon sm:text-xl">
              {EVENT_CONFIG.tagline}
            </p>
            <p className="mt-5 max-w-2xl text-sm leading-relaxed text-slate-600 sm:text-base">
              {EVENT_CONFIG.about}
            </p>

            {/* Date & venue strip */}
            <div className="mt-7 flex flex-wrap gap-3 text-sm">
              <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Date
                </span>
                <p className="font-bold text-slate-900">{EVENT_CONFIG.date}</p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Venue
                </span>
                <p className="font-bold text-slate-900">{EVENT_CONFIG.venue}</p>
              </div>
            </div>

            {/* Primary CTAs */}
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/events" className="btn-primary px-6 py-3 text-base">
                Register Now
              </Link>
              <Link to="/events" className="btn-secondary px-6 py-3 text-base">
                Explore Events
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Event highlights */}
      <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
          <div>
            <h2 className="text-2xl font-bold text-slate-900 sm:text-3xl">
              Event Highlights
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Competitions designed to test coding, design, knowledge, and engineering.
            </p>
          </div>
          <Link to="/events" className="text-sm font-semibold text-accent hover:underline">
            View full rules & team sizes →
          </Link>
        </div>

        <div className="mt-7 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {EVENT_CONFIG.highlights.map((item) => (
            <div
              key={item.title}
              className="card p-5 transition hover:border-accent/40 hover:shadow-md"
            >
              <div className="mb-3 h-1 w-10 rounded-full bg-accent" />
              <h3 className="text-base font-bold text-slate-900">{item.title}</h3>
              <p className="mt-2 text-sm text-slate-600">{item.summary}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section className="border-y border-border bg-white">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <h2 className="text-2xl font-bold text-slate-900 sm:text-3xl">
            How It Works
          </h2>
          <div className="mt-7 grid gap-5 md:grid-cols-3">
            {EVENT_CONFIG.howItWorks.map((item) => (
              <div key={item.step} className="rounded-2xl border border-slate-200 bg-slate-50 p-6">
                <span className="font-mono text-2xl font-extrabold text-accent">
                  {item.step}
                </span>
                <h3 className="mt-3 text-lg font-bold text-slate-900">{item.title}</h3>
                <p className="mt-2 text-sm text-slate-600">{item.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Contact & final CTA */}
      <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
        <div className="card flex flex-col items-start justify-between gap-6 border-blue-200 bg-accent-soft sm:flex-row sm:items-center">
          <div>
            <h2 className="text-xl font-bold text-accent sm:text-2xl">
              Questions or ready to join?
            </h2>
            <p className="mt-1.5 text-sm text-slate-700">
              Organised by{" "}
              <span className="font-semibold text-slate-900">
                {EVENT_CONFIG.organiserName}
              </span>
              . Reach{" "}
              <span className="font-semibold text-slate-900">
                {EVENT_CONFIG.contactName}
              </span>{" "}
              at{" "}
              <span className="font-semibold text-slate-900">
                {EVENT_CONFIG.contactPhone}
              </span>{" "}
              or{" "}
              <a
                href={`mailto:${EVENT_CONFIG.contactEmail}`}
                className="font-semibold text-accent hover:underline"
              >
                {EVENT_CONFIG.contactEmail}
              </a>
              .
            </p>
          </div>
          <Link to="/events" className="btn-primary shrink-0 px-6 py-3">
            Register Now
          </Link>
        </div>
      </section>
    </div>
  );
}
