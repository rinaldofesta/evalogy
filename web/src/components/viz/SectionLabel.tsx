import React from "react";
import { cn } from "@/lib/utils";

export function SectionLabel({
  children,
  className,
}: React.PropsWithChildren<{ className?: string }>) {
  return (
    <div
      className={cn(
        "mb-3 font-mono text-[11px] font-medium uppercase tracking-[0.1em] text-faint",
        className,
      )}
    >
      {children}
    </div>
  );
}
