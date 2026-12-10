import React from "react";
import { Input } from "@/components/ui/input";
import type { ValidationError } from "@/types";

export function FieldLabel({ children }: React.PropsWithChildren) {
  return (
    <span className="mb-1 block font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-faint">
      {children}
    </span>
  );
}

export function Field({ label, value, placeholder, onChange }: {
  label: string;
  value: string;
  placeholder?: string;
  onChange: (v: string) => void;
}) {
  return (
    <label className="block">
      <FieldLabel>{label}</FieldLabel>
      <Input value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export function ValidationErrors({ errors }: { errors: ValidationError[] }) {
  return (
    <ul className="space-y-2 text-xs">
      {errors.map((e, i) => (
        <li key={i} className="border-l-2 border-verdict-unreliable/60 pl-3 text-foreground">
          <div className="font-mono text-[11px] text-faint">{e.location}</div>
          {e.message}
        </li>
      ))}
    </ul>
  );
}
