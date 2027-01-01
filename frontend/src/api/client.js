import axios from "axios";

// In production on Vercel Services, use same-origin relative paths (/api/...)
// In local dev, call FastAPI on http://127.0.0.1:8000 (unless VITE_API_URL overrides).
const API_BASE_URL =
  import.meta.env.VITE_API_URL?.replace(/\/$/, "") ??
  (import.meta.env.PROD ? "" : "http://127.0.0.1:8000");

const ADMIN_EMAIL_KEY = "tf_admin_email";

function readCookie(name) {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : "";
}

// In-memory CSRF fallback (matches tf_csrf cookie)
let memoryCsrfToken = "";

/**
 * Shared Axios instance using HttpOnly session cookies (withCredentials: true)
 * and X-CSRF-Token header on state-changing requests.
 */
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 25000,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  const method = (config.method || "get").toUpperCase();
  if (["POST", "PATCH", "PUT", "DELETE"].includes(method)) {
    const csrf = readCookie("tf_csrf") || memoryCsrfToken;
    if (csrf) {
      config.headers["X-CSRF-Token"] = csrf;
    }
  }
  return config;
});

export function getAdminEmail() {
  return sessionStorage.getItem(ADMIN_EMAIL_KEY) || "";
}

export function saveAdminMeta(csrfToken, adminEmail) {
  if (csrfToken) memoryCsrfToken = csrfToken;
  if (adminEmail) sessionStorage.setItem(ADMIN_EMAIL_KEY, adminEmail);
}

export function clearAdminMeta() {
  memoryCsrfToken = "";
  sessionStorage.removeItem(ADMIN_EMAIL_KEY);
}

/** Extract a readable error message from FastAPI/Pydantic responses (never stack traces). */
export function getApiErrorMessage(error, fallback = "Something went wrong. Please try again.") {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => item.msg?.replace(/^Value error,\s*/i, "") || "Invalid input")
      .join(" | ");
  }
  if (error?.message === "Network Error") {
    return "Cannot reach the backend server. Make sure FastAPI is running.";
  }
  return fallback;
}

// --- Public API ---
export async function fetchEvents() {
  const { data } = await apiClient.get("/api/events");
  return data;
}

export async function submitRegistration(payload) {
  const { data } = await apiClient.post("/api/register", payload);
  return data;
}

export async function fetchPaymentConfig() {
  const { data } = await apiClient.get("/api/payments/config");
  return data;
}

export async function createRazorpayOrder(payload) {
  const { data } = await apiClient.post("/api/payments/razorpay/order", payload);
  return data;
}

export async function verifyRazorpayPayment(payload) {
  const { data } = await apiClient.post("/api/payments/razorpay/verify", payload);
  return data;
}

export async function verifyCertificateById(certificateId) {
  const { data } = await apiClient.get(`/api/verify/${encodeURIComponent(certificateId)}`);
  return data;
}

// --- Admin Auth (Cookie Session + CSRF) ---
export async function adminLogin(password) {
  const { data } = await apiClient.post("/api/admin/login", { password });
  saveAdminMeta(data.csrf_token, data.admin_email);
  return data;
}

export async function adminMe() {
  const { data } = await apiClient.get("/api/admin/me");
  saveAdminMeta(data.csrf_token, data.admin_email);
  return data;
}

export async function adminLogout() {
  try {
    await apiClient.post("/api/admin/logout");
  } finally {
    clearAdminMeta();
  }
}

// --- Admin Dashboard ---
export async function fetchAdminRegistrations({ eventId = "", search = "" } = {}) {
  const params = {};
  if (eventId) params.event_id = eventId;
  if (search) params.search = search;
  const { data } = await apiClient.get("/api/admin/registrations", { params });
  return data;
}

export async function decideTeamPayment(teamId, decision) {
  const { data } = await apiClient.post(`/api/admin/teams/${teamId}/payment`, { decision });
  return data;
}

export async function updateAdminMember(memberId, payload) {
  const { data } = await apiClient.patch(`/api/admin/members/${memberId}`, payload);
  return data;
}

export async function fetchEmailStats(eventId) {
  const { data } = await apiClient.get("/api/admin/email-stats", {
    params: { event_id: eventId },
  });
  return data;
}

export async function previewGuidelinesMail(eventId) {
  const { data } = await apiClient.get(`/api/admin/preview/guidelines/${eventId}`);
  return data;
}

export async function sendTestEmail(eventId, mailType) {
  const { data } = await apiClient.post("/api/admin/send/test", {
    event_id: eventId,
    mail_type: mailType,
  });
  return data;
}

export async function sendGuidelinesBulk(eventId) {
  const { data } = await apiClient.post(`/api/admin/send/guidelines/${eventId}`);
  return data;
}

export async function retryFailedEmails(eventId, mailType) {
  const { data } = await apiClient.post("/api/admin/send/retry-failed", {
    event_id: eventId,
    mail_type: mailType,
  });
  return data;
}

// --- Admin E-Certificates (/admin/certificates) ---
export async function fetchResultsOverview(eventId) {
  const { data } = await apiClient.get(`/api/admin/events/${eventId}/results-overview`);
  return data;
}

export async function saveEventResults(eventId, payload) {
  const { data } = await apiClient.put(`/api/admin/events/${eventId}/results`, payload);
  return data;
}

export async function lockEventResults(eventId) {
  const { data } = await apiClient.post(`/api/admin/events/${eventId}/results/lock`);
  return data;
}

export async function unlockEventResults(eventId, password) {
  const { data } = await apiClient.post(`/api/admin/events/${eventId}/results/unlock`, { password });
  return data;
}

export async function fetchMemberCertificateBlob(memberId, download = false) {
  const response = await apiClient.get(`/api/admin/certificates/pdf/member/${memberId}`, {
    params: { download: download ? 1 : 0 },
    responseType: "blob",
  });
  return response.data;
}

export async function fetchTeamWinnerPdfBlob(teamId, download = false) {
  const response = await apiClient.get(`/api/admin/certificates/pdf/team/${teamId}`, {
    params: { download: download ? 1 : 0 },
    responseType: "blob",
  });
  return response.data;
}

export async function previewCertificateBlob(memberId) {
  return fetchMemberCertificateBlob(memberId, false);
}

export async function prepareCertificateSend(eventId, certType, mode = "pending") {
  const { data } = await apiClient.post("/api/admin/certificates/prepare-send", {
    event_id: eventId,
    cert_type: certType,
    mode,
  });
  return data;
}

export async function confirmCertificateSend(confirmationToken, password) {
  const { data } = await apiClient.post("/api/admin/certificates/confirm-send", {
    confirmation_token: confirmationToken,
    password,
  });
  return data;
}

export async function fetchAuditLogs(limit = 50) {
  const { data } = await apiClient.get("/api/admin/audit-logs", { params: { limit } });
  return data;
}
