"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  HelpCircle,
  Loader2,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { cn } from "@/lib/cn";
import type { CostLevel, QueryStatus } from "@/lib/types";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "icon";
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "secondary",
      size = "md",
      loading = false,
      disabled,
      children,
      type = "button",
      ...props
    },
    ref
  ) => {
    const variantStyles: Record<NonNullable<ButtonProps["variant"]>, string> = {
      primary:
        "bg-[var(--accent)] text-[var(--accent-fg)] border border-transparent hover:bg-[var(--accent-hover)] disabled:opacity-50",
      secondary:
        "bg-[var(--surface)] text-[var(--ink)] border border-[var(--border)] hover:border-[var(--border-strong)] hover:bg-[var(--surface-muted)] disabled:opacity-50",
      ghost:
        "bg-transparent text-[var(--ink-muted)] border border-transparent hover:bg-[var(--surface-muted)] hover:text-[var(--ink)] disabled:opacity-50",
      danger:
        "bg-[var(--danger-soft)] text-[var(--danger)] border border-[var(--danger)]/25 hover:bg-[var(--danger)]/15 disabled:opacity-50",
    };

    const sizeStyles: Record<NonNullable<ButtonProps["size"]>, string> = {
      sm: "h-9 min-w-9 px-3 text-xs gap-1.5 sm:h-8",
      md: "h-11 px-3.5 text-sm gap-2 sm:h-9",
      icon: "h-11 w-11 p-0 sm:h-9 sm:w-9",
    };

    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled || loading}
        className={cn(
          "inline-flex shrink-0 items-center justify-center rounded-md font-medium whitespace-nowrap transition-colors duration-150 ease-[var(--ease-operate)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-1 focus-visible:ring-offset-[var(--bg)] disabled:cursor-not-allowed",
          variantStyles[variant],
          sizeStyles[size],
          className
        )}
        {...props}
      >
        {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
        {children}
      </button>
    );
  }
);
Button.displayName = "Button";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  tone?: "neutral" | "accent" | "safe" | "warn" | "danger";
}

export function Badge({
  className,
  tone = "neutral",
  children,
  ...props
}: BadgeProps) {
  const toneStyles: Record<NonNullable<BadgeProps["tone"]>, string> = {
    neutral:
      "bg-[var(--surface-muted)] text-[var(--ink-muted)] border-[var(--border)]",
    accent:
      "bg-[var(--accent-soft)] text-[var(--accent)] border-[var(--accent)]/20",
    safe: "bg-[var(--safe-soft)] text-[var(--safe)] border-[var(--safe)]/25",
    warn: "bg-[var(--warn-soft)] text-[var(--warn)] border-[var(--warn)]/25",
    danger:
      "bg-[var(--danger-soft)] text-[var(--danger)] border-[var(--danger)]/25",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        toneStyles[tone],
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}

const STATUS_META: Record<
  QueryStatus,
  { label: string; tone: BadgeProps["tone"]; icon: React.ComponentType<{ className?: string }> }
> = {
  verified: { label: "Verified", tone: "safe", icon: CheckCircle2 },
  blocked: { label: "Blocked", tone: "danger", icon: ShieldAlert },
  needs_confirmation: {
    label: "Needs Confirmation",
    tone: "warn",
    icon: AlertTriangle,
  },
  ambiguous: { label: "Ambiguous", tone: "accent", icon: HelpCircle },
  error: { label: "Error", tone: "danger", icon: XCircle },
};

export function StatusPill({
  status,
  className,
}: {
  status: QueryStatus;
  className?: string;
}) {
  const meta = STATUS_META[status] || STATUS_META.error;
  const Icon = meta.icon;
  return (
    <Badge tone={meta.tone} className={className}>
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{meta.label}</span>
    </Badge>
  );
}

export function CostBadge({
  level,
  score,
}: {
  level: CostLevel;
  score?: number;
}) {
  const toneMap: Record<CostLevel, BadgeProps["tone"]> = {
    low: "safe",
    medium: "warn",
    high: "danger",
    blocked: "danger",
  };
  const label = level.charAt(0).toUpperCase() + level.slice(1);
  return (
    <Badge tone={toneMap[level] || "neutral"} className="font-mono tabular-nums">
      <span>{label} cost</span>
      {typeof score === "number" && <span>({score})</span>}
    </Badge>
  );
}

export function Surface({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-lg border border-[var(--border)] bg-[var(--surface)]",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "h-11 w-full rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 text-sm text-[var(--ink)] placeholder:text-[var(--ink-muted)]/80 transition-colors duration-150 focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)]/20 disabled:cursor-not-allowed disabled:opacity-50 sm:h-9",
      className
    )}
    {...props}
  />
));
Input.displayName = "Input";

export const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <select
    ref={ref}
    className={cn(
      "h-11 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 pr-8 text-sm text-[var(--ink)] transition-colors duration-150 focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)]/20 disabled:cursor-not-allowed disabled:opacity-50 sm:h-9",
      className
    )}
    {...props}
  >
    {children}
  </select>
));
Select.displayName = "Select";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "w-full resize-none rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--ink)] placeholder:text-[var(--ink-muted)]/80 transition-colors duration-150 focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)]/20 disabled:cursor-not-allowed disabled:opacity-50",
      className
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "skeleton-shimmer rounded-md bg-[var(--surface-muted)]",
        className
      )}
    />
  );
}

export function CopyButton({
  text,
  label = "Copy",
  className,
}: {
  text: string;
  label?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);

  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard blocked
    }
  };

  return (
    <Button
      variant="secondary"
      size="sm"
      onClick={onCopy}
      aria-label={copied ? "Copied to clipboard" : label}
      className={className}
    >
      {copied ? (
        <>
          <Check className="h-3.5 w-3.5 text-[var(--safe)]" aria-hidden="true" />
          <span className="text-[var(--safe)]">Copied</span>
        </>
      ) : (
        <>
          <Copy className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{label}</span>
        </>
      )}
    </Button>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-lg border border-dashed border-[var(--border-strong)] bg-[var(--surface)] px-6 py-12 text-center",
        className
      )}
    >
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--surface-muted)] text-[var(--ink-muted)]">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </div>
      <h3 className="text-sm font-semibold text-[var(--ink)]">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-[var(--ink-muted)]">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-col gap-3 border-b border-[var(--border)] pb-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
          {title}
        </h1>
        {description && (
          <p className="mt-1 max-w-2xl text-sm text-[var(--ink-muted)]">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
