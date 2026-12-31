import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  adminLogout,
  adminMe,
  clearAdminMeta,
  decideTeamPayment,
  fetchAdminRegistrations,
  fetchEmailStats,
  fetchEvents,
  getAdminEmail,
  getApiErrorMessage,
  previewCertificateBlob,
  previewGuidelinesMail,
  retryFailedEmails,
  sendGuidelinesBulk,
  sendTestEmail,
  updateAdminMember,
} from "../api/client";
import ConfirmDialog from "../components/ConfirmDialog";
import StatusBanner from "../components/StatusBanner";
import AdminLogin from "./AdminLogin";

const POSITION_OPTIONS = ["", "1st Place", "2nd Place", "3rd Place", "Runner Up", "Special Mention"];

export default function AdminDashboard() {
  const [authChecked, setAuthChecked] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [events, setEvents] = useState([]);
  const [selectedEventId, setSelectedEventId] = useState("");
  const [search, setSearch] = useState("");

  const [rows, setRows] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(false);
  const [savingId, setSavingId] = useState("");
  const [banner, setBanner] = useState(null); // { type, message }

  const [testMailType, setTestMailType] = useState("guidelines");
  const [sendingAction, setSendingAction] = useState(false);

  // Confirm modal state
  const [confirmState, setConfirmState] = useState({ open: false, action: null });

  // Preview modal state (HTML guidelines or PDF certificate blob URL)
  const [previewModal, setPreviewModal] = useState({
    open: false,
    kind: "html",
    subject: "",
    html: "",
    pdfUrl: "",
  });

  function closePreviewModal() {
    if (previewModal.pdfUrl) {
      URL.revokeObjectURL(previewModal.pdfUrl);
    }
    setPreviewModal({ open: false, kind: "html", subject: "", html: "", pdfUrl: "" });
  }

  const handleUnauthorized = useCallback((err) => {
    if (err?.response?.status === 401) {
      clearAdminMeta();
      setAuthenticated(false);
      return true;
    }
    return false;
  }, []);

  useEffect(() => {
    async function check() {
      try {
        await adminMe();
        setAuthenticated(true);
      } catch {
        setAuthenticated(false);
      } finally {
        setAuthChecked(true);
      }
    }
    check();
  }, []);

  const loadData = useCallback(
    async (eventIdOverride, searchOverride) => {
      if (!authenticated) return;
      const evId = eventIdOverride ?? selectedEventId;
      const q = searchOverride ?? search;

      setLoading(true);
      try {
        const [evList, regs] = await Promise.all([
          fetchEvents(),
          fetchAdminRegistrations({ eventId: evId, search: q }),
        ]);
        setEvents(evList);
        setRows(regs);

        const activeEvId = evId || evList[0]?.event_id || "";
        if (!evId && activeEvId) {
          setSelectedEventId(activeEvId);
        }
        if (activeEvId) {
          const emailStats = await fetchEmailStats(activeEvId);
          setStats(emailStats);
        }
      } catch (err) {
        if (!handleUnauthorized(err)) {
          setBanner({ type: "error", message: getApiErrorMessage(err, "Failed to load dashboard data.") });
        }
      } finally {
        setLoading(false);
      }
    },
    [authenticated, selectedEventId, search, handleUnauthorized]
  );

  useEffect(() => {
    if (authenticated) {
      loadData();
    }
  }, [authenticated]); // eslint-disable-line react-hooks/exhaustive-deps

  async function handleLogout() {
    await adminLogout();
    setAuthenticated(false);
    setRows([]);
    setStats(null);
  }

  async function handleEventFilterChange(newEventId) {
    setSelectedEventId(newEventId);
    setBanner(null);
    await loadData(newEventId, search);
  }

  async function handleSearchSubmit(e) {
    e.preventDefault();
    await loadData(selectedEventId, search);
  }

  async function handleMemberUpdate(memberId, patch) {
    setSavingId(memberId);
    setBanner(null);
    try {
      await updateAdminMember(memberId, patch);
      setRows((prev) =>
        prev.map((row) => (row.member_id === memberId ? { ...row, ...patch } : row))
      );
      if (selectedEventId) {
        const updatedStats = await fetchEmailStats(selectedEventId);
        setStats(updatedStats);
      }
      setBanner({ type: "success", message: `Updated ${memberId}.` });
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Update failed.") });
      }
    } finally {
      setSavingId("");
    }
  }

  async function handlePaymentDecision(teamId, decision) {
    setSavingId(teamId);
    setBanner(null);
    try {
      const res = await decideTeamPayment(teamId, decision);
      setBanner({ type: decision === "approve" ? "success" : "warning", message: res.message });
      await loadData(selectedEventId, search);
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Payment update failed.") });
      }
    } finally {
      setSavingId("");
    }
  }

  async function handlePreviewGuidelines() {
    if (!selectedEventId) return;
    setBanner(null);
    try {
      const data = await previewGuidelinesMail(selectedEventId);
      setPreviewModal({ open: true, kind: "html", subject: data.subject, html: data.html, pdfUrl: "" });
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Could not load preview.") });
      }
    }
  }

  async function handlePreviewCertificate(row) {
    setBanner(null);
    try {
      const blob = await previewCertificateBlob(row.member_id);
      const url = URL.createObjectURL(blob);
      const label = row.position ? `Winner (${row.position})` : "Participation";
      setPreviewModal({
        open: true,
        kind: "pdf",
        subject: `${label} Certificate — ${row.name}`,
        html: "",
        pdfUrl: url,
      });
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Could not preview certificate.") });
      }
    }
  }

  async function handleSendTest() {
    if (!selectedEventId) return;
    setSendingAction(true);
    setBanner(null);
    try {
      const res = await sendTestEmail(selectedEventId, testMailType);
      setBanner({
        type: "success",
        message: `Test ${res.mail_type} email sent to ${res.to} (check console logs in dev mode).`,
      });
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Test email failed.") });
      }
    } finally {
      setSendingAction(false);
    }
  }

  async function executeConfirmedAction() {
    const action = confirmState.action;
    if (!action || !selectedEventId) return;

    setSendingAction(true);
    setBanner(null);
    try {
      let res;
      if (action.type === "guidelines") {
        res = await sendGuidelinesBulk(selectedEventId);
      } else if (action.type === "retry") {
        res = await retryFailedEmails(selectedEventId, action.mailType);
      }
      setBanner({ type: "success", message: res?.message || "Action queued." });
      setConfirmState({ open: false, action: null });
      // Refresh stats after a short beat so background console sends reflect
      setTimeout(() => loadData(selectedEventId, search), 1200);
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Action failed.") });
      }
      setConfirmState({ open: false, action: null });
    } finally {
      setSendingAction(false);
    }
  }

  if (!authChecked) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-12">
        <StatusBanner type="loading" message="Checking admin session..." />
      </div>
    );
  }

  if (!authenticated) {
    return <AdminLogin onSuccess={() => setAuthenticated(true)} />;
  }

  const selectedEvent = events.find((e) => e.event_id === selectedEventId);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-accent">
            Admin Dashboard
          </p>
          <h1 className="mt-0.5 text-2xl font-extrabold text-slate-900 sm:text-3xl">
            Manage Registrations & Emails
          </h1>
          <p className="mt-1 text-xs text-slate-600">
            Admin email: <span className="text-slate-800">{getAdminEmail()}</span>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link to="/admin/certificates" className="btn-primary py-2 text-xs">
            E-Certificates & Winners →
          </Link>
          <button
            type="button"
            onClick={() => loadData(selectedEventId, search)}
            className="btn-secondary py-2 text-xs"
            disabled={loading}
          >
            Refresh
          </button>
          <button type="button" onClick={handleLogout} className="btn-secondary py-2 text-xs">
            Logout
          </button>
        </div>
      </div>

      {banner && (
        <div className="mt-5">
          <StatusBanner type={banner.type} message={banner.message} />
        </div>
      )}

      {/* Filters */}
      <div className="card mt-6 flex flex-col gap-4 md:flex-row md:items-end">
        <div className="w-full md:w-64">
          <label htmlFor="admin-event" className="mb-1 block text-xs font-medium text-slate-700">
            Event
          </label>
          <select
            id="admin-event"
            value={selectedEventId}
            onChange={(e) => handleEventFilterChange(e.target.value)}
            className="input-field"
          >
            {events.map((ev) => (
              <option key={ev.event_id} value={ev.event_id}>
                {ev.name}
              </option>
            ))}
          </select>
        </div>

        <form onSubmit={handleSearchSubmit} className="flex flex-1 gap-2">
          <div className="flex-1">
            <label htmlFor="admin-search" className="mb-1 block text-xs font-medium text-slate-700">
              Search
            </label>
            <input
              id="admin-search"
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Name, email, team name, team ID, college..."
              className="input-field"
            />
          </div>
          <button type="submit" className="btn-secondary self-end py-2.5 text-xs">
            Search
          </button>
        </form>
      </div>

      {/* Email Stats */}
      {stats && selectedEvent && (
        <div className="mt-6 grid gap-4 md:grid-cols-3">
          {["confirmation", "guidelines", "certificate"].map((mailType) => {
            const s = stats[mailType] || { total: 0, sent: 0, pending: 0, failed: 0 };
            const canRetry = s.failed > 0;
            return (
              <div key={mailType} className="card p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold capitalize text-slate-900">{mailType} Mails</h2>
                  {canRetry && (
                    <button
                      type="button"
                      onClick={() =>
                        setConfirmState({
                          open: true,
                          action: { type: "retry", mailType },
                        })
                      }
                      className="text-xs font-semibold text-amber-700 hover:underline"
                    >
                      Retry Failed ({s.failed})
                    </button>
                  )}
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                  <div className="rounded-lg bg-slate-50 p-2">
                    <p className="text-lg font-bold text-emerald-700">{s.sent}</p>
                    <p className="text-[11px] text-slate-600">Sent</p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2">
                    <p className="text-lg font-bold text-accent">{s.pending}</p>
                    <p className="text-[11px] text-slate-600">Pending</p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2">
                    <p className="text-lg font-bold text-rose-600">{s.failed}</p>
                    <p className="text-[11px] text-slate-600">Failed</p>
                  </div>
                </div>
                {mailType === "certificate" && (
                  <p className="mt-2 text-[11px] text-slate-500">
                    Counts only members with attended = yes. Winner cert if position is filled.
                  </p>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Email Action Toolbar */}
      {selectedEvent && (
        <div className="card mt-6 flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handlePreviewGuidelines}
              className="btn-secondary py-2 text-xs"
            >
              Preview Guidelines Mail
            </button>

            <button
              type="button"
              onClick={() =>
                setConfirmState({
                  open: true,
                  action: { type: "guidelines" },
                })
              }
              disabled={sendingAction}
              className="btn-primary py-2 text-xs"
            >
              Send Guidelines ({stats?.guidelines?.pending ?? 0} pending)
            </button>

            <Link to="/admin/certificates" className="btn-primary py-2 text-xs">
              Manage & Send Certificates →
            </Link>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={testMailType}
              onChange={(e) => setTestMailType(e.target.value)}
              className="input-field py-2 text-xs"
              aria-label="Test mail type"
            >
              <option value="guidelines">Test: Guidelines</option>
              <option value="confirmation">Test: Confirmation</option>
              <option value="certificate">Test: Certificate</option>
            </select>
            <button
              type="button"
              onClick={handleSendTest}
              disabled={sendingAction}
              className="btn-secondary shrink-0 py-2 text-xs"
            >
              Send Test Mail
            </button>
          </div>
        </div>
      )}

      {/* Registrations Table */}
      <div className="card mt-6 overflow-hidden p-0">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-sm font-bold text-slate-900">
            Registrations ({rows.length})
          </h2>
          {loading && <span className="text-xs text-accent">Loading...</span>}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase tracking-wider text-slate-600">
              <tr>
                <th className="px-4 py-3">Team</th>
                <th className="px-4 py-3">Member</th>
                <th className="px-4 py-3">Contact</th>
                <th className="px-4 py-3">College / Branch</th>
                <th className="px-4 py-3">Payment</th>
                <th className="px-4 py-3">Attended</th>
                <th className="px-4 py-3">Winner Position</th>
                <th className="px-4 py-3">Certificate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {!loading && rows.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-600">
                    No registrations found for this filter.
                  </td>
                </tr>
              )}
              {rows.map((row) => (
                <tr key={row.member_id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <p className="font-mono font-semibold text-accent">{row.team_id}</p>
                    <p className="text-slate-700">{row.team_name}</p>
                  </td>
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-900">
                      {row.name}{" "}
                      {row.is_leader === "yes" && (
                        <span className="ml-1 rounded bg-accent-soft px-1.5 py-0.5 text-[10px] text-accent">
                          Leader
                        </span>
                      )}
                    </p>
                    <p className="text-slate-500">{row.member_id}</p>
                  </td>
                  <td className="px-4 py-3">
                    <p className="text-slate-800">{row.email}</p>
                    <p className="text-slate-600">{row.phone}</p>
                  </td>
                  <td className="px-4 py-3">
                    <p className="text-slate-800">{row.college}</p>
                    <p className="text-slate-600">
                      {row.branch} · {row.year}
                    </p>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        row.payment_status === "verified"
                          ? "bg-emerald-50 text-emerald-700"
                          : row.payment_status === "rejected"
                          ? "bg-rose-50 text-rose-700"
                          : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {row.payment_status || "verified"}
                    </span>
                    <p className="mt-1 text-[11px] text-slate-700">
                      {row.payment_mode === "free" ? "Free" : `₹${row.amount || 0} (${row.payment_mode})`}
                    </p>
                    {row.utr && (
                      <p className="font-mono text-[10px] text-slate-600">UTR: {row.utr}</p>
                    )}
                    {row.payment_status === "pending" && row.payment_mode === "upi_manual" && (
                      <div className="mt-1.5 flex gap-1.5">
                        <button
                          type="button"
                          disabled={savingId === row.team_id}
                          onClick={() => handlePaymentDecision(row.team_id, "approve")}
                          className="rounded bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 hover:bg-emerald-100"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={savingId === row.team_id}
                          onClick={() => handlePaymentDecision(row.team_id, "reject")}
                          className="rounded bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700 hover:bg-rose-100"
                        >
                          Reject
                        </button>
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <select
                      value={row.attended === "yes" ? "yes" : "no"}
                      disabled={savingId === row.member_id}
                      onChange={(e) =>
                        handleMemberUpdate(row.member_id, { attended: e.target.value })
                      }
                      className={`rounded-md border px-2 py-1 text-xs font-medium ${
                        row.attended === "yes"
                          ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                          : "border-slate-200 bg-slate-50 text-slate-700"
                      }`}
                    >
                      <option value="no">No</option>
                      <option value="yes">Yes</option>
                    </select>
                  </td>
                  <td className="px-4 py-3">
                    <select
                      value={row.position || ""}
                      disabled={savingId === row.member_id}
                      onChange={(e) =>
                        handleMemberUpdate(row.member_id, { position: e.target.value })
                      }
                      className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs text-slate-800"
                    >
                      {POSITION_OPTIONS.map((pos) => (
                        <option key={pos || "none"} value={pos}>
                          {pos || "— Participation —"}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-col items-start gap-1">
                      <button
                        type="button"
                        onClick={() => handlePreviewCertificate(row)}
                        className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-accent hover:border-accent"
                      >
                        Preview PDF
                      </button>
                      {row.certificate_id && (
                        <a
                          href={`/verify/${encodeURIComponent(row.certificate_id)}`}
                          target="_blank"
                          rel="noreferrer"
                          className="font-mono text-[10px] text-slate-600 hover:text-accent"
                        >
                          {row.certificate_id}
                        </a>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Confirm Dialog */}
      <ConfirmDialog
        open={confirmState.open}
        title={
          confirmState.action?.type === "retry"
            ? `Retry failed ${confirmState.action?.mailType} emails?`
            : confirmState.action?.type === "certificates"
            ? `Send certificates for ${selectedEvent?.name}?`
            : `Send guidelines for ${selectedEvent?.name}?`
        }
        message={
          confirmState.action?.type === "retry"
            ? `This will retry sending failed ${confirmState.action?.mailType} emails for ${selectedEvent?.name} in the background (~1 email/sec). Anyone already sent will be skipped.`
            : confirmState.action?.type === "certificates"
            ? `This will generate PDF certificates in memory and email ${stats?.certificate?.pending ?? 0} unsent attended member(s) in ${selectedEvent?.name} at ~1 email/sec. Winner certificates are sent automatically when Winner Position is set.`
            : `This will send event-day guidelines to ${stats?.guidelines?.pending ?? 0} unsent member(s) in ${selectedEvent?.name} at ~1 email/sec. Already-sent members are automatically skipped.`
        }
        confirmLabel={
          confirmState.action?.type === "retry"
            ? "Retry Failed"
            : confirmState.action?.type === "certificates"
            ? "Send Certificates"
            : "Send Guidelines"
        }
        loading={sendingAction}
        onConfirm={executeConfirmedAction}
        onCancel={() => setConfirmState({ open: false, action: null })}
      />

      {/* Preview Modal (Guidelines HTML or Certificate PDF) */}
      {previewModal.open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-100/50 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
        >
          <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white">
            <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-wider text-accent">
                  {previewModal.kind === "pdf" ? "Certificate PDF Preview" : "Email Preview"}
                </p>
                <p className="truncate text-sm font-bold text-slate-900">{previewModal.subject}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                {previewModal.kind === "pdf" && previewModal.pdfUrl && (
                  <a
                    href={previewModal.pdfUrl}
                    download="certificate-preview.pdf"
                    className="btn-primary py-1.5 text-xs"
                  >
                    Download PDF
                  </a>
                )}
                <button
                  type="button"
                  onClick={closePreviewModal}
                  className="btn-secondary py-1.5 text-xs"
                >
                  Close
                </button>
              </div>
            </div>
            {previewModal.kind === "pdf" ? (
              <iframe
                title="Certificate PDF Preview"
                src={previewModal.pdfUrl}
                className="h-[72vh] w-full bg-slate-100"
              />
            ) : (
              <iframe
                title="Guidelines Email Preview"
                sandbox=""
                srcDoc={previewModal.html}
                className="h-[70vh] w-full bg-white"
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
