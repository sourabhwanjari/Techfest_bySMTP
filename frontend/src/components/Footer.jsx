import { Link } from "react-router-dom";
import { EVENT_CONFIG } from "../config/eventConfig";

export default function Footer() {
  return (
    <footer className="mt-16 border-t border-border bg-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-8 text-sm text-slate-600 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div>
          <p className="font-bold text-accent">{EVENT_CONFIG.festName}</p>
          <p className="mt-0.5 text-slate-500">{EVENT_CONFIG.collegeName}</p>
        </div>
        <div className="flex flex-col gap-1 sm:items-end">
          <p>
            Organised by{" "}
            <span className="font-semibold text-slate-800">{EVENT_CONFIG.organiserName}</span>
          </p>
          <p className="text-xs text-slate-500">
            Coordinator: <span className="text-slate-700">{EVENT_CONFIG.contactName}</span>{" "}
            ({EVENT_CONFIG.contactPhone}) ·{" "}
            <a href={`mailto:${EVENT_CONFIG.contactEmail}`} className="font-medium text-accent hover:underline">
              {EVENT_CONFIG.contactEmail}
            </a>
          </p>
          <div className="mt-1 flex gap-4 text-xs">
            <Link to="/events" className="text-slate-600 hover:text-accent">
              Events
            </Link>
            <Link to="/events" className="text-slate-600 hover:text-accent">
              Register
            </Link>
            <Link to="/admin" className="text-slate-400 hover:text-accent">
              Admin
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
