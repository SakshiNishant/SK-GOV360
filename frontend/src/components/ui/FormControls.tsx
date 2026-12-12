import { useId, type InputHTMLAttributes, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";

interface BaseFieldProps {
  label: string;
  error?: string;
  hint?: string;
  requiredMark?: boolean;
}

const INPUT_BASE =
  "w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] transition-colors focus:border-[var(--accent-primary)] focus:outline-none disabled:opacity-60";

export function InputField({
  label,
  error,
  hint,
  requiredMark,
  id,
  className = "",
  ...rest
}: BaseFieldProps & InputHTMLAttributes<HTMLInputElement>) {
  const autoId = useId();
  const fieldId = id ?? autoId;
  const descId = hint || error ? `${fieldId}-desc` : undefined;

  return (
    <div className="space-y-1">
      <label htmlFor={fieldId} className="block text-xs font-medium text-[var(--text-secondary)]">
        {label}
        {requiredMark && <span className="ml-0.5 text-red-600">*</span>}
      </label>
      <input
        id={fieldId}
        aria-invalid={Boolean(error)}
        aria-describedby={descId}
        className={`${INPUT_BASE} ${error ? "border-red-500" : ""} ${className}`}
        {...rest}
      />
      {(error || hint) && (
        <p
          id={descId}
          className={`text-xs ${error ? "text-red-600 dark:text-red-400" : "text-[var(--text-muted)]"}`}
        >
          {error || hint}
        </p>
      )}
    </div>
  );
}

export function SelectField({
  label,
  error,
  hint,
  requiredMark,
  id,
  className = "",
  children,
  ...rest
}: BaseFieldProps & SelectHTMLAttributes<HTMLSelectElement>) {
  const autoId = useId();
  const fieldId = id ?? autoId;
  const descId = hint || error ? `${fieldId}-desc` : undefined;

  return (
    <div className="space-y-1">
      <label htmlFor={fieldId} className="block text-xs font-medium text-[var(--text-secondary)]">
        {label}
        {requiredMark && <span className="ml-0.5 text-red-600">*</span>}
      </label>
      <select
        id={fieldId}
        aria-invalid={Boolean(error)}
        aria-describedby={descId}
        className={`${INPUT_BASE} ${error ? "border-red-500" : ""} ${className}`}
        {...rest}
      >
        {children}
      </select>
      {(error || hint) && (
        <p
          id={descId}
          className={`text-xs ${error ? "text-red-600 dark:text-red-400" : "text-[var(--text-muted)]"}`}
        >
          {error || hint}
        </p>
      )}
    </div>
  );
}

export function TextareaField({
  label,
  error,
  hint,
  requiredMark,
  id,
  className = "",
  rows = 3,
  ...rest
}: BaseFieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const autoId = useId();
  const fieldId = id ?? autoId;
  const descId = hint || error ? `${fieldId}-desc` : undefined;

  return (
    <div className="space-y-1">
      <label htmlFor={fieldId} className="block text-xs font-medium text-[var(--text-secondary)]">
        {label}
        {requiredMark && <span className="ml-0.5 text-red-600">*</span>}
      </label>
      <textarea
        id={fieldId}
        rows={rows}
        aria-invalid={Boolean(error)}
        aria-describedby={descId}
        className={`${INPUT_BASE} ${error ? "border-red-500" : ""} ${className}`}
        {...rest}
      />
      {(error || hint) && (
        <p
          id={descId}
          className={`text-xs ${error ? "text-red-600 dark:text-red-400" : "text-[var(--text-muted)]"}`}
        >
          {error || hint}
        </p>
      )}
    </div>
  );
}
