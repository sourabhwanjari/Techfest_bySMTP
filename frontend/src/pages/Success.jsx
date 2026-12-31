import { useState } from "react";
import { Link, useLocation } from "react-router-dom";

export default function Success() {
  const { state } = useLocation();
  const registration = state?.registration;
  const [copied, setCopied] = useState(false);

  const isPending = registration?.payment_status === "pending";

  async function copyTeamId() {
    if (!registration?.team_id) return;
    try {
      await navigator.clipboard.writeText(registration.team_id);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-16 sm:px-6">
      <div className="card text-center">
        <div
          className={`mx-auto flex h-14 w-14 items-center justify-center rounded-full ring-1 ${
            isPending
              ? "bg-amber-50 text-amber-600 ring-amber-200"
              : "bg-emerald-50 text-emerald-600 ring-emerald-200"
          }`}
        >
          {isPending ? (
            <svg className="h-7 w-7" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          ) : (
            <svg className="h-7 w-7" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
            </svg>
          )}
        </div>

        <h1 className="mt-5 text-3xl font-extrabold text-slate-900">
          {isPending ? "Payment Pending Verification" : "Registration Confirmed!"}
        </h1>

        {registration ? (
          <>
            <p className="mt-3 text-sm text-slate-600">
              Your team <strong className="text-slate-900">{registration.team_name}</strong>{" "}
              is {isPending ? "submitted" : "confirmed"} for{" "}
              <strong className="text-accent">{registration.event_name}</strong>.
            </p>

            <div className="mx-auto mt-6 max-w-sm rounded-xl border border-blue-200 bg-accent-soft p-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Your Team ID
              </p>
              <p className="mt-1 font-mono text-2xl font-extrabold tracking-wide text-accent">
                {registration.team_id}
              </p>
              <button
                type="button"
                onClick={copyTeamId}
                className="mt-3 rounded-md border border-blue-200 bg-white px-3 py-1 text-xs font-semibold text-accent hover:bg-blue-50"
              >
                {copied ? "Copied!" : "Copy Team ID"}
              </button>
            </div>

            <div
              className={`mt-6 rounded-xl border p-4 text-sm ${
                isPending
                  ? "border-amber-200 bg-amber-50 text-amber-900"
                  : "border-slate-200 bg-slate-50 text-slate-700"
              }`}
            >
              {isPending ? (
                <>
                  Our admin will match your 12-digit UTR with the bank statement and click{" "}
                  <strong>Approve</strong>. Confirmation emails will be sent to{" "}
                  <strong>every team member</strong> once your payment is verified.
                </>
              ) : (
                <>
                  Individual confirmation emails (no CC) with your Team ID, event details,
                  and member list are being sent to <strong>every member</strong> of your team.
                  Please check each inbox (and spam/promotions).
                </>
              )}
            </div>
          </>
        ) : (
          <p className="mt-3 text-sm text-slate-600">
            No recent registration details found in this tab. If you just registered,
            please check your email for your Team ID.
          </p>
        )}

        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <Link to="/events" className="btn-secondary">
            Browse Other Events
          </Link>
          <Link to="/" className="btn-primary">
            Back to Home
          </Link>
        </div>
      </div>
    </div>
  );
}
