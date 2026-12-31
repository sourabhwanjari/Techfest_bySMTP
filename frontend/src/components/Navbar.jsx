import { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { EVENT_CONFIG } from "../config/eventConfig";

const NAV_ITEMS = [
  { to: "/", label: "Home" },
  { to: "/events", label: "Events" },
];

export default function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false);

  const linkClass = ({ isActive }) =>
    `text-sm font-semibold transition ${
      isActive ? "text-accent" : "text-slate-600 hover:text-accent"
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-white/95 shadow-sm backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
        <Link to="/" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent font-extrabold text-white shadow-sm">
            TK
          </span>
          <div className="leading-tight">
            <span className="block text-sm font-extrabold tracking-tight text-accent sm:text-base">
              {EVENT_CONFIG.festName}
            </span>
            <span className="hidden text-[11px] font-medium text-slate-500 sm:block">
              {EVENT_CONFIG.collegeName}
            </span>
          </div>
        </Link>

        {/* Desktop nav */}
        <nav className="hidden items-center gap-7 sm:flex">
          {NAV_ITEMS.map((item) => (
            <NavLink key={item.to} to={item.to} className={linkClass} end={item.to === "/"}>
              {item.label}
            </NavLink>
          ))}
          <Link to="/events" className="btn-primary py-2 text-xs">
            Register Now
          </Link>
        </nav>

        {/* Mobile menu button */}
        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          aria-label="Toggle navigation menu"
          className="rounded-lg border border-slate-300 p-2 text-slate-700 hover:bg-slate-50 sm:hidden"
        >
          <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            {menuOpen ? (
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            ) : (
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
            )}
          </svg>
        </button>
      </div>

      {/* Mobile dropdown */}
      {menuOpen && (
        <nav className="border-t border-border bg-white px-4 py-3 sm:hidden">
          <div className="flex flex-col gap-3">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={linkClass}
                onClick={() => setMenuOpen(false)}
              >
                {item.label}
              </NavLink>
            ))}
            <Link
              to="/events"
              className="btn-primary w-full py-2 text-xs"
              onClick={() => setMenuOpen(false)}
            >
              Register Now
            </Link>
          </div>
        </nav>
      )}
    </header>
  );
}
