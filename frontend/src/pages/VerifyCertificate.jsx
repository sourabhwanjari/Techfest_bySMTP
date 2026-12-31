import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getApiErrorMessage, verifyCertificateById } from "../api/client";
import StatusBanner from "../components/StatusBanner";
import { EVENT_CONFIG } from "../config/eventConfig";

/**
 * Public certificate verification page at /verify/:id.
 * Privacy guarantee: backend returns ONLY name, event, and position.
 */
export default function VerifyCertificate() {
  const { id } = useParams();
  const [loading, setLoading] = useState(true);
  const [cert, setCert] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      setLoading(true);
      setError("");
      try {
        const data = await verifyCertificateById(id);
        setCert(data);
      } catch (err) {
        setError(getApiErrorMessage(err, "Certificate ID could not be verified."));
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id]);

  return (
    <div className="mx-auto max-w-xl px-4 py-16 sm:px-6">
      <div className="card space-y-5 text-center">
        <p className="text-xs font-semibold uppercase tracking-wider text-accent">
          {EVENT_CONFIG.festName} Certificate Verification
        </p>

        {loading && <StatusBanner type="loading" message="Verifying certificate ID..." />}

        {!loading && error && (
          <>
            <StatusBanner type="error" message={error} />
            <p className="text-xs text-slate-600">
              Double-check the Certificate ID printed at the bottom of the PDF.
            </p>
          </>
        )}

        {!loading && cert && (
          <>
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200">
              <svg className="h-7 w-7" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
              </svg>
            </div>

            <h1 className="text-2xl font-extrabold text-slate-900">Verified Certificate</h1>

            <dl className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-5 text-left text-sm">
              <div>
                <dt className="text-xs uppercase tracking-wider text-slate-500">Certificate ID</dt>
                <dd className="mt-0.5 font-mono font-bold text-accent">{cert.certificate_id}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wider text-slate-500">Name</dt>
                <dd className="mt-0.5 text-lg font-bold text-slate-900">{cert.name}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wider text-slate-500">Event</dt>
                <dd className="mt-0.5 font-semibold text-slate-800">{cert.event}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wider text-slate-500">Position</dt>
                <dd className="mt-0.5 font-semibold text-amber-700">{cert.position}</dd>
              </div>
            </dl>
          </>
        )}

        <Link to="/" className="btn-secondary mt-2">
          Back to Home
        </Link>
      </div>
    </div>
  );
}
