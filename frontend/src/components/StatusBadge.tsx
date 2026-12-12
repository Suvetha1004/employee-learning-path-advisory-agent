import React from "react";

interface BadgeProps {
  variant?: "navy" | "blue" | "emerald" | "amber" | "rose" | "slate";
  children: React.ReactNode;
}

const STYLES: Record<NonNullable<BadgeProps["variant"]>, string> = {
  navy: "bg-navy-900 text-white border-navy-900",
  blue: "bg-blue-50 text-blue-700 border-blue-200",
  emerald: "bg-emerald-50 text-emerald-700 border-emerald-200",
  amber: "bg-amber-50 text-amber-800 border-amber-200",
  rose: "bg-rose-50 text-rose-700 border-rose-200",
  slate: "bg-slate-100 text-slate-700 border-slate-200",
};

export const StatusBadge: React.FC<BadgeProps> = ({ variant = "slate", children }) => (
  <span
    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${STYLES[variant]}`}
  >
    {children}
  </span>
);

export const EmptyStateCard: React.FC<{
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}> = ({ title, description, actionLabel, onAction }) => (
  <div className="rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
    <h3 className="text-base font-semibold text-navy-900">{title}</h3>
    <p className="mx-auto mt-2 max-w-lg text-sm text-slate-600">{description}</p>
    {actionLabel && onAction && (
      <button
        type="button"
        onClick={onAction}
        className="mt-4 inline-flex items-center rounded-lg bg-navy-800 px-4 py-2 text-sm font-medium text-white transition hover:bg-navy-700"
      >
        {actionLabel}
      </button>
    )}
  </div>
);
