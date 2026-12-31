import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  adminLogout,
  adminMe,
  clearAdminMeta,
  confirmCertificateSend,
  fetchAuditLogs,
  fetchEvents,
  fetchMemberCertificateBlob,
  fetchResultsOverview,
  fetchTeamWinnerPdfBlob,
  getAdminEmail,
  getApiErrorMessage,
  lockEventResults,
  prepareCertificateSend,
  saveEventResults,
  unlockEventResults,
  updateAdminMember,
} from "../api/client";
import StatusBanner from "../components/StatusBanner";
import AdminLogin from "./AdminLogin";

export default function AdminCertificates() {
  const [authChecked, setAuthChecked] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);

  const [events, setEvents] = useState([]);
  const [selectedEventId, setSelectedEventId] = useState("");
  const [overview, setOverview] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);

  const [firstTeam, setFirstTeam] = useState("");
  const [secondTeam, setSecondTeam] = useState("");
  const [thirdTeam, setThirdTeam] = useState("");

  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState(null);

  // Unlock modal
  const [unlockModalOpen, setUnlockModalOpen] = useState(false);
  const [unlockPassword, setUnlockPassword] = useState("");

  // PDF preview modal
  const [pdfModal, setPdfModal] = useState({ open: false, title: "", url: "", filename: "" });

  // Mandatory send-permission modal
  const [sendModal, setSendModal] = useState({
    open: false,
    prepared: null,
    sampleUrl: "",
    password: "",
  });

  const handleUnauthorized = useCallback((err) => {
    if (err?.response?.status === 401) {
      clearAdminMeta();
      setAuthenticated(false);
      return true;
    }
    return false;
  }, []);

  // Verify real server-side cookie session on mount
  useEffect(() => {
    async function checkSession() {
      try {
        await adminMe();
        setAuthenticated(true);
      } catch {
        setAuthenticated(false);
      } finally {
        setAuthChecked(true);
      }
    }
    checkSession();
  }, []);

  const loadAll = useCallback(
    async (eventIdOverride) => {
      if (!authenticated) return;
      setLoading(true);
      try {
        const evList = await fetchEvents();
        setEvents(evList);
        const activeId = eventIdOverride || selectedEventId || evList[0]?.event_id || "";
        if (activeId && activeId !== selectedEventId) {
          setSelectedEventId(activeId);
        }
        if (activeId) {
          const [ov, logs] = await Promise.all([
            fetchResultsOverview(activeId),
            fetchAuditLogs(30),
          ]);
          setOverview(ov);
          setFirstTeam(ov.result?.first_team_id || "");
          setSecondTeam(ov.result?.second_team_id || "");
          setThirdTeam(ov.result?.third_team_id || "");
          setAuditLogs(logs);
        }
      } catch (err) {
        if (!handleUnauthorized(err)) {
          setBanner({ type: "error", message: getApiErrorMessage(err, "Could not load certificates data.") });
        }
      } finally {
        setLoading(false);
      }
    },
    [authenticated, selectedEventId, handleUnauthorized]
  );

  useEffect(() => {
    if (authenticated) {
      loadAll();
    }
  }, [authenticated]); // eslint-disable-line react-hooks/exhaustive-deps

  function closePdfModal() {
    if (pdfModal.url) URL.revokeObjectURL(pdfModal.url);
    setPdfModal({ open: false, title: "", url: "", filename: "" });
  }

  function closeSendModal() {
    if (sendModal.sampleUrl) URL.revokeObjectURL(sendModal.sampleUrl);
    setSendModal({ open: false, prepared: null, sampleUrl: "", password: "" });
  }

  async function handleLogout() {
    await adminLogout();
    setAuthenticated(false);
    setOverview(null);
  }

  async function handleSaveResults() {
    const chosen = [firstTeam, secondTeam, thirdTeam].filter(Boolean);
    if (new Set(chosen).size !== chosen.length) {
      setBanner({
        type: "error",
        message: "One team cannot hold two ranks. Please pick distinct teams (no ties).",
      });
      return;
    }

    setBusy(true);
    setBanner(null);
    try {
      await saveEventResults(selectedEventId, {
        first_team_id: firstTeam,
        second_team_id: secondTeam,
        third_team_id: thirdTeam,
      });
      setBanner({ type: "success", message: "Winner results saved and synced to Members." });
      await loadAll(selectedEventId);
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Could not save results.") });
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleLockResults() {
    setBusy(true);
    setBanner(null);
    try {
      await lockEventResults(selectedEventId);
      setBanner({ type: "success", message: "Results locked. Unlock requires your password." });
      await loadAll(selectedEventId);
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Could not lock results.") });
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleUnlockSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setBanner(null);
    try {
      await unlockEventResults(selectedEventId, unlockPassword);
      setUnlockPassword("");
      setUnlockModalOpen(false);
      setBanner({ type: "success", message: "Results unlocked (action logged in AuditLog)." });
      await loadAll(selectedEventId);
    } catch (err) {
      setBanner({ type: "error", message: getApiErrorMessage(err, "Unlock failed.") });
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleAttendance(memberId, attended) {
    setBusy(true);
    setBanner(null);
    try {
      await updateAdminMember(memberId, { attended });
      await loadAll(selectedEventId);
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Attendance update failed.") });
      }
    } finally {
      setBusy(false);
    }
  }

  async function openMemberPdf(member, download = false) {
    setBanner(null);
    try {
      const blob = await fetchMemberCertificateBlob(member.member_id, download);
      const url = URL.createObjectURL(blob);
      if (download) {
        const a = document.createElement("a");
        a.href = url;
        a.download = `Techkruti_${member.name.replace(/\W+/g, "_")}.pdf`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        return;
      }
      setPdfModal({
        open: true,
        title: `Certificate — ${member.name}`,
        url,
        filename: `Techkruti_${member.name.replace(/\W+/g, "_")}.pdf`,
      });
    } catch (err) {
      setBanner({ type: "error", message: getApiErrorMessage(err, "Could not load PDF.") });
    }
  }

  async function openTeamPdf(team, download = false, printNow = false) {
    setBanner(null);
    try {
      const blob = await fetchTeamWinnerPdfBlob(team.team_id, download);
      const url = URL.createObjectURL(blob);
      if (download) {
        const a = document.createElement("a");
        a.href = url;
        a.download = `Techkruti_${team.rank}_${team.team_name.replace(/\W+/g, "_")}.pdf`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        return;
      }
      setPdfModal({
        open: true,
        title: `${team.rank} Place Team PDF — ${team.team_name}`,
        url,
        filename: `Techkruti_${team.rank}_${team.team_name.replace(/\W+/g, "_")}.pdf`,
      });
      if (printNow) {
        const w = window.open(url, "_blank");
        if (w) w.addEventListener("load", () => w.print());
      }
    } catch (err) {
      setBanner({ type: "error", message: getApiErrorMessage(err, "Could not load team PDF.") });
    }
  }

  async function handlePrepareSend(certType, mode = "pending") {
    setBusy(true);
    setBanner(null);
    try {
      const prepared = await prepareCertificateSend(selectedEventId, certType, mode);
      if (!prepared.can_send) {
        setBanner({ type: "warning", message: prepared.message });
        return;
      }
      let sampleUrl = "";
      if (prepared.sample_member_id) {
        try {
          const sampleBlob = await fetchMemberCertificateBlob(prepared.sample_member_id, false);
          sampleUrl = URL.createObjectURL(sampleBlob);
        } catch {
          sampleUrl = "";
        }
      }
      setSendModal({ open: true, prepared, sampleUrl, password: "" });
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Could not prepare send.") });
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmSend(e) {
    e.preventDefault();
    if (!sendModal.prepared?.confirmation_token) return;
    if (!sendModal.password) {
      setBanner({ type: "error", message: "Please re-enter your admin password to confirm." });
      return;
    }

    setBusy(true);
    setBanner(null);
    try {
      const res = await confirmCertificateSend(
        sendModal.prepared.confirmation_token,
        sendModal.password
      );
      closeSendModal();
      setBanner({ type: "success", message: res.message });
      setTimeout(() => loadAll(selectedEventId), 1500);
    } catch (err) {
      if (!handleUnauthorized(err)) {
        setBanner({ type: "error", message: getApiErrorMessage(err, "Send confirmation failed.") });
      }
    } finally {
      setBusy(false);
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

  const isLocked = overview?.result?.locked === "yes";
  const teams = overview?.teams || [];
  const stats = overview?.stats || {};

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-accent">
            Secure E-Certificates
          </p>
          <h1 className="mt-0.5 text-2xl font-extrabold text-slate-900 sm:text-3xl">
            Winners, Locking & Certificate Dispatch
          </h1>
          <p className="mt-1 text-xs text-slate-600">
            Signed in as <span className="text-slate-800">{getAdminEmail()}</span>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/admin" className="btn-secondary py-2 text-xs">
            ← Registrations Dashboard
          </Link>
          <button type="button" onClick={handleLogout} className="btn-secondary py-2 text-xs">
            Logout
          </button>
        </div>
      </div>

      {banner && <StatusBanner type={banner.type} message={banner.message} />}

      {/* Event Selector + Daily Quota */}
      <div className="card flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="w-full md:w-72">
          <label htmlFor="cert-event" className="mb-1 block text-xs font-medium text-slate-700">
            Choose Event
          </label>
          <select
            id="cert-event"
            value={selectedEventId}
            onChange={(e) => {
              setSelectedEventId(e.target.value);
              loadAll(e.target.value);
            }}
            className="input-field"
          >
            {events.map((ev) => (
              <option key={ev.event_id} value={ev.event_id}>
                {ev.name}
              </option>
            ))}
          </select>
        </div>

        {overview && (
          <div className="flex flex-wrap gap-3 text-xs">
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
              <span className="text-slate-600">Daily Mail Quota:</span>{" "}
              <strong className="text-accent">
                {stats.daily_remaining ?? 0} / {stats.daily_limit ?? 400} left
              </strong>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
              <span className="text-slate-600">Status:</span>{" "}
              <strong className={isLocked ? "text-amber-700" : "text-emerald-700"}>
                {isLocked ? "LOCKED" : "Editable"}
              </strong>
            </div>
          </div>
        )}
      </div>

      {/* Winner Ranks Panel */}
      {overview && (
        <div className="card space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Winner Ranks (No Ties / No Duplicates)</h2>
              <p className="text-xs text-slate-600">
                Every member of a ranked team gets a Winner certificate instead of a Participation certificate.
              </p>
            </div>
            {isLocked ? (
              <button
                type="button"
                onClick={() => setUnlockModalOpen(true)}
                className="btn-secondary border-amber-300 py-2 text-xs text-amber-700"
              >
                Unlock Results (Password Required)
              </button>
            ) : (
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleSaveResults}
                  className="btn-primary py-2 text-xs"
                >
                  Save results
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleLockResults}
                  className="btn-secondary py-2 text-xs"
                >
                  Lock results
                </button>
              </div>
            )}
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {[
              { label: "First Place", value: firstTeam, setter: setFirstTeam },
              { label: "Second Place", value: secondTeam, setter: setSecondTeam },
              { label: "Third Place", value: thirdTeam, setter: setThirdTeam },
            ].map((slot) => (
              <div key={slot.label}>
                <label className="mb-1 block text-xs font-semibold text-amber-700">
                  {slot.label}
                </label>
                <select
                  value={slot.value}
                  disabled={isLocked || busy}
                  onChange={(e) => slot.setter(e.target.value)}
                  className="input-field"
                >
                  <option value="">— None —</option>
                  {teams.map((t) => (
                    <option key={t.team_id} value={t.team_id}>
                      {t.team_name} ({t.team_id})
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Send Participation & Winner Controls */}
      {overview && (
        <div className="grid gap-4 md:grid-cols-2">
          {[
            {
              key: "participation",
              title: "Participation Certificates",
              subtitle: "Present members in verified teams (excluding winners)",
              data: stats.participation || { sent: 0, pending: 0, failed: 0 },
              label: "Send participation",
            },
            {
              key: "winner",
              title: "Winner Certificates",
              subtitle: "All members of First, Second & Third ranked teams",
              data: stats.winner || { sent: 0, pending: 0, failed: 0 },
              label: "Send winner",
            },
          ].map((box) => (
            <div key={box.key} className="card space-y-4">
              <div>
                <h2 className="text-base font-bold text-slate-900">{box.title}</h2>
                <p className="text-xs text-slate-600">{box.subtitle}</p>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded-lg bg-slate-50 p-2">
                  <p className="text-lg font-bold text-emerald-700">{box.data.sent}</p>
                  <p className="text-slate-600">Sent</p>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <p className="text-lg font-bold text-accent">{box.data.pending}</p>
                  <p className="text-slate-600">Pending</p>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <p className="text-lg font-bold text-rose-600">{box.data.failed}</p>
                  <p className="text-slate-600">Failed</p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handlePrepareSend(box.key, "pending")}
                  className="btn-primary py-2 text-xs"
                >
                  {box.label} ({box.data.pending})
                </button>
                {box.data.failed > 0 && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handlePrepareSend(box.key, "retry_failed")}
                    className="btn-secondary border-amber-300 py-2 text-xs text-amber-700"
                  >
                    Retry failed ({box.data.failed})
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Teams & Members Table */}
      {overview && (
        <div className="space-y-4">
          <h2 className="text-lg font-bold text-slate-900">Teams, Attendance & Certificates</h2>
          {loading && <StatusBanner type="loading" message="Refreshing..." />}
          {teams.length === 0 ? (
            <StatusBanner type="info" message="No teams registered for this event yet." />
          ) : (
            teams.map((team) => (
              <div key={team.team_id} className="card space-y-3 p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-base font-bold text-slate-900">
                      {team.team_name}{" "}
                      <span className="font-mono text-xs text-accent">({team.team_id})</span>
                      {team.rank && (
                        <span className="ml-2 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700">
                          {team.rank} Place
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-slate-600">
                      Payment:{" "}
                      <span
                        className={
                          team.payment_status === "verified" ? "text-emerald-700" : "text-amber-700"
                        }
                      >
                        {team.payment_status}
                      </span>{" "}
                      ({team.payment_mode})
                    </p>
                  </div>

                  {team.rank && (
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => openTeamPdf(team, true)}
                        className="btn-secondary py-1.5 text-xs"
                      >
                        Download Team PDF
                      </button>
                      <button
                        type="button"
                        onClick={() => openTeamPdf(team, false, true)}
                        className="btn-secondary py-1.5 text-xs"
                      >
                        Print Team PDF
                      </button>
                    </div>
                  )}
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] text-left text-xs">
                    <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-600">
                      <tr>
                        <th className="py-2 pr-3">Name</th>
                        <th className="py-2 pr-3">Email</th>
                        <th className="py-2 pr-3">Present</th>
                        <th className="py-2 pr-3">Cert ID</th>
                        <th className="py-2">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {team.members.map((m) => (
                        <tr key={m.member_id}>
                          <td className="py-2.5 pr-3 font-medium text-slate-900">{m.name}</td>
                          <td className="py-2.5 pr-3 text-slate-700">{m.email}</td>
                          <td className="py-2.5 pr-3">
                            <select
                              value={m.attended === "yes" ? "yes" : "no"}
                              disabled={busy}
                              onChange={(e) => handleToggleAttendance(m.member_id, e.target.value)}
                              className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-xs"
                            >
                              <option value="no">No</option>
                              <option value="yes">Yes</option>
                            </select>
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-600">
                            {m.certificate_id ? (
                              <a
                                href={`/verify/${encodeURIComponent(m.certificate_id)}`}
                                target="_blank"
                                rel="noreferrer"
                                className="text-accent hover:underline"
                              >
                                {m.certificate_id}
                              </a>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td className="py-2.5 flex flex-wrap gap-1.5">
                            <button
                              type="button"
                              onClick={() => openMemberPdf(m, false)}
                              className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] text-accent hover:border-accent"
                            >
                              Preview
                            </button>
                            {team.rank && (
                              <button
                                type="button"
                                onClick={() => openMemberPdf(m, true)}
                                className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] text-amber-700 hover:border-amber-500"
                              >
                                Download
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* Audit Log */}
      <div className="card space-y-3">
        <h2 className="text-sm font-bold text-slate-900">Recent Audit Log</h2>
        <div className="max-h-60 overflow-y-auto text-xs">
          {auditLogs.length === 0 ? (
            <p className="text-slate-500">No audit entries yet.</p>
          ) : (
            <table className="w-full text-left">
              <thead className="border-b border-slate-200 text-[10px] uppercase text-slate-500">
                <tr>
                  <th className="py-1.5 pr-3">Time (UTC)</th>
                  <th className="py-1.5 pr-3">Action</th>
                  <th className="py-1.5 pr-3">Event</th>
                  <th className="py-1.5">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {auditLogs.map((log) => (
                  <tr key={log.audit_id}>
                    <td className="py-1.5 pr-3 font-mono text-[10px] text-slate-600">{log.timestamp}</td>
                    <td className="py-1.5 pr-3 font-semibold text-accent">{log.action}</td>
                    <td className="py-1.5 pr-3 text-slate-700">{log.event_id || "—"}</td>
                    <td className="py-1.5 text-slate-600">{log.details}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Unlock Results Password Modal */}
      {unlockModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-100/50 p-4" role="dialog" aria-modal="true">
          <form onSubmit={handleUnlockSubmit} className="card w-full max-w-md space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Unlock Results</h3>
            <p className="text-xs text-slate-700">
              Re-enter your admin password to unlock results for this event. This action will be recorded in AuditLog.
            </p>
            <input
              type="password"
              value={unlockPassword}
              onChange={(e) => setUnlockPassword(e.target.value)}
              placeholder="Admin password"
              className="input-field"
              autoFocus
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setUnlockModalOpen(false);
                  setUnlockPassword("");
                }}
                className="btn-secondary py-2 text-xs"
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className="btn-primary py-2 text-xs">
                Unlock
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Mandatory Send Confirmation Modal (5-min single-use token + password) */}
      {sendModal.open && sendModal.prepared && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-100/50 p-4" role="dialog" aria-modal="true">
          <form
            onSubmit={handleConfirmSend}
            className="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white"
          >
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-amber-700">
                  Permission Required (Token expires in 5 min)
                </p>
                <h3 className="text-base font-bold text-slate-900">
                  Confirm {sendModal.prepared.cert_type} certificates — {sendModal.prepared.event_name} ({sendModal.prepared.count} recipients)
                </h3>
              </div>
              <button type="button" onClick={closeSendModal} className="btn-secondary py-1.5 text-xs">
                Cancel
              </button>
            </div>

            <div className="grid flex-1 gap-4 overflow-y-auto p-5 md:grid-cols-2">
              <div className="space-y-3">
                <p className="text-xs text-slate-700">
                  Each member below will receive ONLY their own PDF certificate (no CC, no BCC).
                </p>
                <div className="max-h-64 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs space-y-1.5">
                  {sendModal.prepared.recipients.map((r) => (
                    <div key={r.member_id} className="border-b border-slate-200 pb-1 last:border-0">
                      <p className="font-semibold text-slate-900">
                        {r.name} {r.rank ? `(${r.rank})` : ""}
                      </p>
                      <p className="text-slate-600">{r.email}</p>
                    </div>
                  ))}
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-800">
                    Re-enter Admin Password to Authorize *
                  </label>
                  <input
                    type="password"
                    value={sendModal.password}
                    onChange={(e) => setSendModal((prev) => ({ ...prev, password: e.target.value }))}
                    placeholder="Admin password"
                    className="input-field"
                    required
                  />
                </div>
              </div>

              <div className="flex flex-col">
                <p className="mb-2 text-xs font-semibold text-slate-700">Sample Certificate Preview</p>
                {sendModal.sampleUrl ? (
                  <iframe
                    title="Sample Certificate Preview"
                    src={sendModal.sampleUrl}
                    className="h-72 w-full flex-1 rounded-xl border border-slate-200 bg-slate-100"
                  />
                ) : (
                  <div className="flex h-72 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-600">
                    Sample preview unavailable
                  </div>
                )}
              </div>
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3.5">
              <p className="text-[11px] text-slate-600">
                Daily quota remaining after this batch:{" "}
                {Math.max(0, sendModal.prepared.daily_remaining - sendModal.prepared.count)}
              </p>
              <div className="flex gap-2">
                <button type="button" onClick={closeSendModal} className="btn-secondary py-2 text-xs">
                  Cancel
                </button>
                <button type="submit" disabled={busy} className="btn-primary py-2 text-xs">
                  {busy ? "Sending..." : "Yes, send"}
                </button>
              </div>
            </div>
          </form>
        </div>
      )}

      {/* PDF Preview Modal */}
      {pdfModal.open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-100/50 p-4" role="dialog" aria-modal="true">
          <div className="flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <p className="truncate text-sm font-bold text-slate-900">{pdfModal.title}</p>
              <div className="flex gap-2">
                <a href={pdfModal.url} download={pdfModal.filename} className="btn-primary py-1.5 text-xs">
                  Download PDF
                </a>
                <button type="button" onClick={closePdfModal} className="btn-secondary py-1.5 text-xs">
                  Close
                </button>
              </div>
            </div>
            <iframe title={pdfModal.title} src={pdfModal.url} className="h-[72vh] w-full bg-slate-100" />
          </div>
        </div>
      )}
    </div>
  );
}
