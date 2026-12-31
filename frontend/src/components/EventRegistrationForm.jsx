import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  createRazorpayOrder,
  getApiErrorMessage,
  submitRegistration,
  verifyRazorpayPayment,
} from "../api/client";
import StatusBanner from "./StatusBanner";

const YEAR_OPTIONS = ["1st Year", "2nd Year", "3rd Year", "4th Year", "Other"];
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const UTR_REGEX = /^\d{12}$/;

function createEmptyMember() {
  return {
    name: "",
    email: "",
    phone: "",
    college: "",
    branch: "",
    year: "1st Year",
  };
}

function adjustMembersForEvent(currentMembers, event) {
  let next = Array.isArray(currentMembers) && currentMembers.length > 0
    ? [...currentMembers]
    : [createEmptyMember()];
  while (next.length < event.min_size) {
    next.push(createEmptyMember());
  }
  if (next.length > event.max_size) {
    next = next.slice(0, event.max_size);
  }
  return next;
}

/**
 * Single reusable Google-Forms-style registration component driven by event config.
 * Steps: Team > Members > Payment (skipped if free) > Review
 * Persists typed data in localStorage across page refreshes.
 */
export default function EventRegistrationForm({ event, paymentConfig }) {
  const navigate = useNavigate();
  const storageKey = `techkruti_draft_${event.event_id}`;
  const isFree = Number(event.fee_inr || 0) === 0;
  const paymentMode = (paymentConfig?.payment_mode || "razorpay").toLowerCase();
  const extraQuestions = Array.isArray(event.extra_questions) ? event.extra_questions : [];

  const steps = useMemo(
    () => (isFree ? ["Team", "Members", "Review"] : ["Team", "Members", "Payment", "Review"]),
    [isFree]
  );

  // Restore draft safely from localStorage
  const initialDraft = useMemo(() => {
    try {
      const saved = localStorage.getItem(storageKey);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  }, [storageKey]);

  const [stepIndex, setStepIndex] = useState(0);
  const [teamName, setTeamName] = useState(initialDraft?.teamName || "");
  const [extraAnswers, setExtraAnswers] = useState(initialDraft?.extraAnswers || {});
  const [members, setMembers] = useState(() =>
    adjustMembersForEvent(initialDraft?.members, event)
  );
  const [utr, setUtr] = useState(initialDraft?.utr || "");
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Save draft on every change so refreshing never wipes typed input
  useEffect(() => {
    try {
      localStorage.setItem(
        storageKey,
        JSON.stringify({ teamName, extraAnswers, members, utr })
      );
    } catch {
      // Ignore storage quota errors
    }
  }, [storageKey, teamName, extraAnswers, members, utr]);

  const currentStep = steps[stepIndex];
  const progressPct = Math.round(((stepIndex + 1) / steps.length) * 100);

  function clearDraft() {
    try {
      localStorage.removeItem(storageKey);
    } catch {
      // ignore
    }
  }

  function clearError(key) {
    if (errors[key]) {
      setErrors((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    }
  }

  function updateMember(index, field, value) {
    setMembers((prev) =>
      prev.map((m, i) => (i === index ? { ...m, [field]: value } : m))
    );
    clearError(`members.${index}.${field}`);
  }

  function addMember() {
    if (members.length >= event.max_size) return;
    setMembers((prev) => [...prev, createEmptyMember()]);
  }

  function removeMember(index) {
    if (index === 0 || members.length <= event.min_size) return;
    setMembers((prev) => prev.filter((_, i) => i !== index));
    setErrors({});
  }

  function validateTeamStep() {
    const nextErrors = {};
    if (teamName.trim().length < 2) {
      nextErrors.teamName = "Team name must be at least 2 characters.";
    }
    extraQuestions.forEach((q) => {
      const val = String(extraAnswers[q.name] || "").trim();
      if (q.required && !val) {
        nextErrors[`extra.${q.name}`] = `${q.label} is required.`;
      } else if (q.max_length && val.length > q.max_length) {
        nextErrors[`extra.${q.name}`] = `Keep this under ${q.max_length} characters.`;
      }
    });
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  }

  function validateMembersStep() {
    const nextErrors = {};
    const seenEmails = new Set();

    members.forEach((m, i) => {
      const email = m.email.trim().toLowerCase();
      const digits = m.phone.replace(/\D/g, "");

      if (m.name.trim().length < 2) {
        nextErrors[`members.${i}.name`] = "Enter full name (min 2 characters).";
      }
      if (!EMAIL_REGEX.test(email)) {
        nextErrors[`members.${i}.email`] = "Enter a valid email address.";
      } else if (seenEmails.has(email)) {
        nextErrors[`members.${i}.email`] = "Duplicate email inside this team.";
      } else {
        seenEmails.add(email);
      }
      if (digits.length < 10) {
        nextErrors[`members.${i}.phone`] = "Enter at least 10 digits.";
      }
      if (m.college.trim().length < 2) {
        nextErrors[`members.${i}.college`] = "College name is required.";
      }
      if (m.branch.trim().length < 2) {
        nextErrors[`members.${i}.branch`] = "Branch is required.";
      }
      if (!m.year) {
        nextErrors[`members.${i}.year`] = "Select year.";
      }
    });

    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  }

  function validatePaymentStep() {
    if (isFree || paymentMode === "razorpay") return true;
    const nextErrors = {};
    if (!UTR_REGEX.test(utr.trim())) {
      nextErrors.utr = "Enter the exact 12-digit numeric UTR from your UPI receipt.";
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  }

  function goNext() {
    setSubmitError("");
    if (currentStep === "Team" && !validateTeamStep()) return;
    if (currentStep === "Members" && !validateMembersStep()) return;
    if (currentStep === "Payment" && !validatePaymentStep()) return;
    setStepIndex((prev) => Math.min(prev + 1, steps.length - 1));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function goBack() {
    setSubmitError("");
    setStepIndex((prev) => Math.max(prev - 1, 0));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function buildPayload() {
    return {
      event_id: event.event_id,
      team_name: teamName.trim(),
      extra_answers: extraAnswers,
      members: members.map((m) => ({
        name: m.name.trim(),
        email: m.email.trim().toLowerCase(),
        phone: m.phone.trim(),
        college: m.college.trim(),
        branch: m.branch.trim(),
        year: m.year,
      })),
      ...(paymentMode === "upi_manual" && !isFree ? { utr: utr.trim() } : {}),
    };
  }

  async function handleFinalSubmit() {
    setSubmitError("");
    if (!validateTeamStep() || !validateMembersStep() || !validatePaymentStep()) {
      return;
    }

    setSubmitting(true);
    try {
      const payload = buildPayload();

      // Case 1: Free event OR manual UPI mode
      if (isFree || paymentMode === "upi_manual") {
        const result = await submitRegistration(payload);
        clearDraft();
        navigate("/success", { state: { registration: result } });
        return;
      }

      // Case 2: Razorpay mode (backend computes amount & creates order)
      if (!window.Razorpay) {
        setSubmitError("Razorpay Checkout failed to load. Refresh the page and try again.");
        setSubmitting(false);
        return;
      }

      const orderData = await createRazorpayOrder(payload);

      const options = {
        key: orderData.key_id,
        amount: orderData.amount_paise,
        currency: orderData.currency,
        name: "Techkruti — TGPCET Nagpur",
        description: `${orderData.event_name} (${orderData.team_name})`,
        order_id: orderData.order_id,
        prefill: {
          name: members[0]?.name || "",
          email: members[0]?.email || "",
          contact: members[0]?.phone || "",
        },
        theme: { color: "#0F3D6E" },
        handler: async (response) => {
          try {
            const verified = await verifyRazorpayPayment({
              team_id: orderData.team_id,
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            });
            clearDraft();
            navigate("/success", {
              state: {
                registration: {
                  ...verified,
                  amount: orderData.amount_inr,
                  payment_mode: "razorpay",
                  message:
                    "Payment verified! Confirmation emails are being sent individually to every team member.",
                },
              },
            });
          } catch (err) {
            setSubmitError(
              getApiErrorMessage(err, "Payment verification failed. Contact the organiser with your Team ID.")
            );
            setSubmitting(false);
          }
        },
        modal: {
          ondismiss: () => {
            setSubmitError(
              `Payment was cancelled. Your order (${orderData.team_id}) is still pending — please do not close this tab before completing payment.`
            );
            setSubmitting(false);
          },
        },
      };

      const rzp = new window.Razorpay(options);
      rzp.open();
    } catch (err) {
      setSubmitError(getApiErrorMessage(err, "Could not submit registration."));
      setSubmitting(false);
    }
  }

  const upiLink =
    paymentConfig?.upi_id && !isFree
      ? `upi://pay?pa=${encodeURIComponent(paymentConfig.upi_id)}&pn=${encodeURIComponent(
          paymentConfig.upi_name || "Techkruti"
        )}&am=${encodeURIComponent(event.fee_inr)}&cu=INR&tn=${encodeURIComponent(
          `${event.name} - ${teamName || "Team"}`
        )}`
      : "";

  return (
    <div className="space-y-6">
      {/* Progress bar */}
      <div className="card p-5">
        <div className="mb-3 flex items-center justify-between text-xs font-semibold">
          <span className="text-accent">
            Step {stepIndex + 1} of {steps.length}: {currentStep}
          </span>
          <span className="text-slate-600">{progressPct}% complete</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-50">
          <div
            className="h-full rounded-full bg-accent transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>
        <div className="mt-3 flex justify-between text-[11px] text-slate-600">
          {steps.map((label, idx) => (
            <span
              key={label}
              className={idx === stepIndex ? "font-semibold text-slate-900" : idx < stepIndex ? "text-accent" : ""}
            >
              {label}
            </span>
          ))}
        </div>
      </div>

      {submitError && <StatusBanner type="error" message={submitError} />}

      {/* STEP 1: TEAM & EXTRA QUESTIONS (single column, Google-Forms style) */}
      {currentStep === "Team" && (
        <div className="card space-y-5">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Team Details</h2>
            <p className="mt-1 text-sm text-slate-600">
              Your answers are saved automatically as you type.
            </p>
          </div>

          <div>
            <label htmlFor="team_name" className="mb-2 block text-sm font-medium text-slate-900">
              Team Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="team_name"
              type="text"
              value={teamName}
              onChange={(e) => {
                setTeamName(e.target.value);
                clearError("teamName");
              }}
              placeholder="e.g. Byte Builders"
              className="input-field py-3 text-base"
            />
            {errors.teamName && (
              <p className="mt-1.5 text-xs text-rose-600">{errors.teamName}</p>
            )}
          </div>

          {extraQuestions.map((q) => {
            const value = extraAnswers[q.name] || "";
            const errKey = `extra.${q.name}`;
            return (
              <div key={q.name}>
                <label
                  htmlFor={`extra_${q.name}`}
                  className="mb-2 block text-sm font-medium text-slate-900"
                >
                  {q.label} {q.required && <span className="text-rose-600">*</span>}
                </label>

                {q.type === "select" ? (
                  <select
                    id={`extra_${q.name}`}
                    value={value}
                    onChange={(e) => {
                      setExtraAnswers((prev) => ({ ...prev, [q.name]: e.target.value }));
                      clearError(errKey);
                    }}
                    className="input-field py-3 text-base"
                  >
                    <option value="">Select an option...</option>
                    {(q.options || []).map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </select>
                ) : q.type === "textarea" ? (
                  <textarea
                    id={`extra_${q.name}`}
                    rows={4}
                    value={value}
                    onChange={(e) => {
                      setExtraAnswers((prev) => ({ ...prev, [q.name]: e.target.value }));
                      clearError(errKey);
                    }}
                    placeholder={q.placeholder || ""}
                    className="input-field py-3 text-base"
                  />
                ) : (
                  <input
                    id={`extra_${q.name}`}
                    type="text"
                    value={value}
                    onChange={(e) => {
                      setExtraAnswers((prev) => ({ ...prev, [q.name]: e.target.value }));
                      clearError(errKey);
                    }}
                    placeholder={q.placeholder || ""}
                    className="input-field py-3 text-base"
                  />
                )}

                {errors[errKey] && (
                  <p className="mt-1.5 text-xs text-rose-600">{errors[errKey]}</p>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* STEP 2: MEMBERS (single column per field, Google-Forms style) */}
      {currentStep === "Members" && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-bold text-slate-900">
                Team Members ({members.length} / {event.max_size})
              </h2>
              <p className="text-sm text-slate-600">
                Required team size: {event.min_size === event.max_size ? event.min_size : `${event.min_size}–${event.max_size}`}.
                Member 1 is the Team Leader.
              </p>
            </div>
            {members.length < event.max_size && (
              <button type="button" onClick={addMember} className="btn-secondary py-2.5 text-sm">
                + Add member
              </button>
            )}
          </div>

          {members.map((member, index) => (
            <div key={index} className="card space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-bold text-slate-900">Member {index + 1}</h3>
                  {index === 0 && (
                    <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-semibold text-accent ring-1 ring-blue-200">
                      Team Leader
                    </span>
                  )}
                </div>
                {index > 0 && members.length > event.min_size && (
                  <button
                    type="button"
                    onClick={() => removeMember(index)}
                    className="text-xs font-semibold text-rose-600 hover:text-rose-700"
                  >
                    Remove
                  </button>
                )}
              </div>

              {[
                { key: "name", label: "Full Name (for certificate)", type: "text", placeholder: "Enter full name" },
                { key: "email", label: "Email Address", type: "email", placeholder: "student@college.edu" },
                { key: "phone", label: "Phone Number", type: "tel", placeholder: "+91 9876543210" },
                { key: "college", label: "College Name", type: "text", placeholder: "e.g. TGPCET, Nagpur" },
                { key: "branch", label: "Branch / Department", type: "text", placeholder: "e.g. CSE (Data Science)" },
              ].map((field) => (
                <div key={field.key}>
                  <label className="mb-1.5 block text-sm font-medium text-slate-800">
                    {field.label} <span className="text-rose-600">*</span>
                  </label>
                  <input
                    type={field.type}
                    value={member[field.key]}
                    onChange={(e) => updateMember(index, field.key, e.target.value)}
                    placeholder={field.placeholder}
                    className="input-field py-3 text-base"
                  />
                  {errors[`members.${index}.${field.key}`] && (
                    <p className="mt-1 text-xs text-rose-600">
                      {errors[`members.${index}.${field.key}`]}
                    </p>
                  )}
                </div>
              ))}

              <div>
                <label className="mb-1.5 block text-sm font-medium text-slate-800">
                  Year <span className="text-rose-600">*</span>
                </label>
                <select
                  value={member.year}
                  onChange={(e) => updateMember(index, "year", e.target.value)}
                  className="input-field py-3 text-base"
                >
                  {YEAR_OPTIONS.map((yr) => (
                    <option key={yr} value={yr}>
                      {yr}
                    </option>
                  ))}
                </select>
                {errors[`members.${index}.year`] && (
                  <p className="mt-1 text-xs text-rose-600">
                    {errors[`members.${index}.year`]}
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* STEP 3: PAYMENT (skipped automatically for free events) */}
      {currentStep === "Payment" && (
        <div className="card space-y-5">
          <div>
            <h2 className="text-xl font-bold text-slate-900">Entry Fee Payment</h2>
            <p className="mt-1 text-sm text-slate-600">
              Fee per team is calculated securely by the server:{" "}
              <strong className="text-accent">₹{event.fee_inr}</strong>
            </p>
          </div>

          {paymentMode === "razorpay" ? (
            <div className="rounded-xl border border-blue-200 bg-slate-50 p-5 text-sm text-slate-700">
              <p className="font-semibold text-slate-900">Secure Online Payment (Razorpay)</p>
              <p className="mt-1.5 text-slate-600">
                Click <strong>Continue to Review</strong>, then click{" "}
                <strong>Pay ₹{event.fee_inr} & Submit</strong>. Razorpay Checkout supports
                UPI, Cards, NetBanking, and Wallets. Confirmation emails are sent automatically
                after signature verification.
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-5 text-center">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Scan QR & Pay Exact Amount
                </p>
                <p className="mt-1 text-3xl font-extrabold text-accent">₹{event.fee_inr}</p>

                <img
                  src="/upi-qr.png"
                  alt="UPI Payment QR Code"
                  onError={(e) => {
                    e.currentTarget.style.display = "none";
                  }}
                  className="mx-auto mt-4 h-52 w-52 rounded-xl border border-slate-200 bg-white p-2 object-contain"
                />

                {paymentConfig?.upi_id ? (
                  <p className="mt-3 text-sm text-slate-700">
                    UPI ID:{" "}
                    <strong className="font-mono text-slate-900">{paymentConfig.upi_id}</strong>
                  </p>
                ) : (
                  <p className="mt-3 text-xs text-amber-700">
                    Ask the organiser to set UPI_ID in backend/.env and place upi-qr.png in frontend/public/.
                  </p>
                )}

                {upiLink && (
                  <a href={upiLink} className="btn-secondary mt-3 py-2 text-xs">
                    Open in UPI App
                  </a>
                )}
              </div>

              <div>
                <label htmlFor="utr" className="mb-2 block text-sm font-medium text-slate-900">
                  12-Digit UTR / Transaction Reference Number{" "}
                  <span className="text-rose-600">*</span>
                </label>
                <input
                  id="utr"
                  type="text"
                  inputMode="numeric"
                  maxLength={12}
                  value={utr}
                  onChange={(e) => {
                    setUtr(e.target.value.replace(/\D/g, "").slice(0, 12));
                    clearError("utr");
                  }}
                  placeholder="Enter 12 numeric digits"
                  className="input-field py-3 font-mono text-base tracking-widest"
                />
                {errors.utr && <p className="mt-1.5 text-xs text-rose-600">{errors.utr}</p>}
                <p className="mt-1.5 text-xs text-slate-600">
                  Your registration stays <strong>pending</strong> until an admin matches this UTR
                  against the bank statement and clicks Approve.
                </p>
              </div>
            </div>
          )}
        </div>
      )}

      {/* STEP 4: REVIEW & SUBMIT */}
      {currentStep === "Review" && (
        <div className="card space-y-5">
          <h2 className="text-xl font-bold text-slate-900">Review Your Registration</h2>

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm space-y-2">
            <p><span className="text-slate-600">Event:</span> <strong className="text-slate-900">{event.name}</strong></p>
            <p><span className="text-slate-600">Team Name:</span> <strong className="text-slate-900">{teamName}</strong></p>
            <p>
              <span className="text-slate-600">Fee:</span>{" "}
              <strong className="text-accent">{isFree ? "Free" : `₹${event.fee_inr} (${paymentMode})`}</strong>
            </p>
            {paymentMode === "upi_manual" && !isFree && (
              <p><span className="text-slate-600">UTR:</span> <strong className="font-mono text-slate-900">{utr}</strong></p>
            )}
          </div>

          {extraQuestions.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm space-y-1.5">
              <p className="text-xs font-semibold uppercase tracking-wider text-accent">
                Event Details
              </p>
              {extraQuestions.map((q) => (
                <p key={q.name}>
                  <span className="text-slate-600">{q.label}:</span>{" "}
                  <span className="text-slate-900">{extraAnswers[q.name] || "—"}</span>
                </p>
              ))}
            </div>
          )}

          <div className="space-y-2.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-accent">
              Team Members ({members.length})
            </p>
            {members.map((m, i) => (
              <div key={i} className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
                <p className="font-semibold text-slate-900">
                  {m.name} {i === 0 ? "(Team Leader)" : ""}
                </p>
                <p className="mt-0.5 text-slate-700">
                  {m.email} · {m.phone}
                </p>
                <p className="text-slate-600">
                  {m.college} · {m.branch} · {m.year}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Navigation Buttons */}
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={goBack}
          disabled={stepIndex === 0 || submitting}
          className="btn-secondary py-3 px-6"
        >
          Back
        </button>

        {stepIndex < steps.length - 1 ? (
          <button type="button" onClick={goNext} className="btn-primary py-3 px-8">
            Continue
          </button>
        ) : (
          <button
            type="button"
            onClick={handleFinalSubmit}
            disabled={submitting}
            className="btn-primary py-3 px-8"
          >
            {submitting
              ? "Submitting..."
              : isFree
              ? "Submit Registration"
              : paymentMode === "razorpay"
              ? `Pay ₹${event.fee_inr} & Submit`
              : "Submit for Verification"}
          </button>
        )}
      </div>
    </div>
  );
}
