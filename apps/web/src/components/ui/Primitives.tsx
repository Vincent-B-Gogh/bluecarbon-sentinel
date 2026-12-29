import { Loader2 } from "lucide-react";
import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
} from "react";
import { Link } from "react-router-dom";
import type { ProjectStatus } from "../../types/api";

export function Card({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-lg border border-[#50D6BB]/15 bg-[#10252C]/92 shadow-[0_6px_24px_rgba(0,0,0,0.28)] ${className}`}
    >
      {children}
    </div>
  );
}

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
}) {
  const styles: Record<string, string> = {
    primary:
      "bg-[#50D6BB] text-[#07151A] font-semibold hover:bg-[#6ae0c8] disabled:bg-[#50D6BB]/30 disabled:text-[#99AFAD]",
    secondary:
      "border border-[#50D6BB]/25 bg-[#142F36]/90 text-[#EDF7F4] hover:border-[#50D6BB]/45 hover:bg-[#193a42] disabled:opacity-50",
    danger:
      "border border-[#E06C75]/45 bg-[#2a1418]/75 text-[#f4a5ab] hover:bg-[#3a1a20] disabled:opacity-50",
    ghost:
      "text-[#99AFAD] hover:bg-[#142F36]/80 hover:text-[#EDF7F4] disabled:opacity-50",
  };

  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-3.5 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#50D6BB] disabled:cursor-not-allowed ${styles[variant]} ${className}`}
    />
  );
}

export function Input({
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`w-full rounded-md border border-[#50D6BB]/20 bg-[#07151A]/90 px-3 py-2 text-sm text-[#EDF7F4] placeholder-[#687F80] transition-colors focus:border-[#50D6BB] focus:outline-none focus:ring-1 focus:ring-[#50D6BB]/60 disabled:opacity-60 ${className}`}
    />
  );
}

export function Select({
  className = "",
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={`w-full rounded-md border border-[#50D6BB]/20 bg-[#07151A]/90 px-3 py-2 text-sm text-[#EDF7F4] transition-colors focus:border-[#50D6BB] focus:outline-none focus:ring-1 focus:ring-[#50D6BB]/60 disabled:opacity-60 ${className}`}
    />
  );
}

export function StatusBadge({ status }: { status: ProjectStatus }) {
  const palette: Record<ProjectStatus, string> = {
    ACTIVE: "border-[#A8D58B]/45 bg-[#A8D58B]/12 text-[#A8D58B]",
    DRAFT: "border-[#E7B85B]/45 bg-[#E7B85B]/12 text-[#E7B85B]",
    ARCHIVED: "border-[#687F80]/45 bg-[#142F36]/80 text-[#99AFAD]",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide ${palette[status]}`}
    >
      {status}
    </span>
  );
}

export function RoleBadge({ role }: { role: string | null }) {
  if (!role) return null;
  return (
    <span className="inline-flex items-center rounded-full border border-[#50D6BB]/30 bg-[#50D6BB]/10 px-2.5 py-0.5 text-[11px] font-medium text-[#50D6BB]">
      {role}
    </span>
  );
}

export function ProvenanceBadge({
  provenance,
}: {
  provenance:
    | "OBSERVED"
    | "DERIVED"
    | "MODEL_DERIVED"
    | "REFERENCE_PRODUCT"
    | "ILLUSTRATIVE";
}) {
  const palette: Record<string, string> = {
    OBSERVED: "border-sky-700/70 bg-sky-950/70 text-sky-300",
    DERIVED: "border-teal-700/70 bg-teal-950/70 text-teal-300",
    MODEL_DERIVED: "border-indigo-700/70 bg-indigo-950/70 text-indigo-300",
    REFERENCE_PRODUCT: "border-emerald-700/70 bg-emerald-950/70 text-emerald-300",
    ILLUSTRATIVE: "border-amber-700/70 bg-amber-950/70 text-amber-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-medium uppercase tracking-wide ${
        palette[provenance] ?? "border-slate-700 bg-slate-800 text-slate-300"
      }`}
    >
      {provenance}
    </span>
  );
}

export function Alert({
  variant = "error",
  children,
}: {
  variant?: "error" | "info" | "success";
  children: ReactNode;
}) {
  const styles = {
    error: "border-rose-800/80 bg-rose-950/60 text-rose-200",
    info: "border-sky-800/70 bg-sky-950/50 text-sky-200",
    success: "border-emerald-800/70 bg-emerald-950/50 text-emerald-200",
  };
  return (
    <div
      role={variant === "error" ? "alert" : "status"}
      className={`rounded-md border px-3.5 py-2.5 text-sm leading-relaxed ${styles[variant]}`}
    >
      {children}
    </div>
  );
}

export interface BreadcrumbItem {
  label: string;
  to?: string;
}

export function PageHeader({
  title,
  description,
  breadcrumbs,
  badges,
  actions,
}: {
  title: string;
  description?: string;
  breadcrumbs?: BreadcrumbItem[];
  badges?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800/80 pb-4">
      <div className="min-w-0 space-y-1.5">
        {breadcrumbs && breadcrumbs.length > 0 && (
          <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 text-xs text-slate-400">
            {breadcrumbs.map((crumb, idx) => (
              <span key={`${crumb.label}-${idx}`} className="inline-flex items-center gap-1.5">
                {idx > 0 && <span aria-hidden="true" className="text-slate-600">/</span>}
                {crumb.to ? (
                  <Link
                    to={crumb.to}
                    className="font-medium text-teal-400 transition-colors hover:text-teal-300"
                  >
                    {crumb.label}
                  </Link>
                ) : (
                  <span className="truncate text-slate-300">{crumb.label}</span>
                )}
              </span>
            ))}
          </nav>
        )}
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-100">{title}</h1>
          {badges}
        </div>
        {description && <p className="max-w-3xl text-sm text-slate-400">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export function MetricTile({
  label,
  value,
  hint,
  icon,
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  icon?: ReactNode;
}) {
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between gap-2 text-slate-400">
        <span className="text-[11px] font-medium uppercase tracking-wider">{label}</span>
        {icon}
      </div>
      <div className="tabular-nums mt-2 text-2xl font-semibold text-slate-100">{value}</div>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </Card>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <Card className="flex flex-col items-center justify-center p-8 text-center">
      {icon && <div className="mb-3 text-slate-500">{icon}</div>}
      <h2 className="text-base font-semibold text-slate-100">{title}</h2>
      <p className="mx-auto mt-1.5 max-w-lg text-sm text-slate-400">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </Card>
  );
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div
      role="status"
      className="flex items-center justify-center gap-2.5 rounded-lg border border-slate-800/70 bg-slate-950/40 p-8 text-sm text-slate-400"
    >
      <Loader2 className="h-4 w-4 animate-spin text-teal-400" />
      <span>{label}</span>
    </div>
  );
}
