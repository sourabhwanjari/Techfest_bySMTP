/** Reusable banner for loading, success, warning, and error states. */
export default function StatusBanner({ type = "info", message, children }) {
  const styles = {
    info: "border-slate-200 bg-slate-50 text-slate-700",
    loading: "border-blue-200 bg-blue-50 text-accent",
    success: "border-emerald-200 bg-emerald-50 text-emerald-800",
    warning: "border-amber-200 bg-amber-50 text-amber-800",
    error: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return (
    <div
      role={type === "error" ? "alert" : "status"}
      className={`rounded-xl border px-4 py-3 text-sm ${styles[type] || styles.info}`}
    >
      <div className="flex items-start gap-3">
        {type === "loading" && (
          <span className="mt-0.5 h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-accent border-t-transparent" />
        )}
        <div className="min-w-0 flex-1">
          {message && <p className="font-medium">{message}</p>}
          {children}
        </div>
      </div>
    </div>
  );
}
