import { forwardRef } from "react";
import type { InputHTMLAttributes, ReactNode } from "react";

interface FieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id" | "className"> {
  id: string;
  label: string;
  icon?: ReactNode;
  trailing?: ReactNode;
  error?: string;
  hint?: string;
}

export const Field = forwardRef<HTMLInputElement, FieldProps>(function Field(
  { id, label, icon, trailing, error, hint, ...inputProps },
  ref,
) {
  const describedBy = [error ? `${id}-error` : "", hint ? `${id}-hint` : ""]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={id}
        className="flex items-center gap-1.5 text-[13px] font-medium text-white/70"
      >
        {label}
      </label>

      <div className="relative">
        {icon ? (
          <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-white/30">
            {icon}
          </span>
        ) : null}

        <input
          id={id}
          ref={ref}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy || undefined}
          className={[
            "field-input",
            icon ? "pl-11" : "",
            trailing ? "pr-12" : "",
            error ? "field-input-error" : "",
          ]
            .filter(Boolean)
            .join(" ")}
          {...inputProps}
        />

        {trailing ? (
          <span className="absolute right-1.5 top-1/2 -translate-y-1/2">{trailing}</span>
        ) : null}
      </div>

      {/* Altura reservada: o erro aparece sem empurrar o layout. */}
      <div className="min-h-[18px]">
        {error ? (
          <p id={`${id}-error`} className="text-[12.5px] font-medium text-red-400">
            {error}
          </p>
        ) : hint ? (
          <p id={`${id}-hint`} className="text-[12.5px] text-white/35">
            {hint}
          </p>
        ) : null}
      </div>
    </div>
  );
});
