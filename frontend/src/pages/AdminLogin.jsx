import { useState } from "react";
import { adminLogin, getApiErrorMessage } from "../api/client";
import StatusBanner from "../components/StatusBanner";
import { EVENT_CONFIG } from "../config/eventConfig";

export default function AdminLogin({ onSuccess }) {
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    if (!password) {
      setError("Enter the admin password.");
      return;
    }

    setLoading(true);
    setError("");
    try {
      await adminLogin(password);
      setPassword("");
      onSuccess();
    } catch (err) {
      setError(getApiErrorMessage(err, "Login failed."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-16 sm:px-6">
      <div className="card space-y-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-accent">
            {EVENT_CONFIG.festName} Admin
          </p>
          <h1 className="mt-1 text-2xl font-extrabold text-slate-900">Organiser Login</h1>
          <p className="mt-1 text-sm text-slate-600">
            Session uses an HttpOnly cookie with 30-minute idle expiry and locks after 5 wrong attempts.
          </p>
        </div>

        {error && <StatusBanner type="error" message={error} />}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="admin-password" className="mb-1.5 block text-sm font-medium text-slate-800">
              Password
            </label>
            <input
              id="admin-password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter admin password"
              className="input-field"
            />
          </div>
          <button type="submit" disabled={loading} className="btn-primary w-full">
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}
