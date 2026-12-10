import { cn } from "@/lib/utils";

export function StatTile({
  label,
  value,
  sub,
  className,
}: {
  label: string;
  value: string;
  sub?: string;
  className?: string;
}) {
  return (
    <div className={cn("border-t border-line pt-3", className)}>
      <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-faint">
        {label}
      </div>
      <div className="mt-1.5 font-mono text-2xl font-semibold tracking-tight tabular-nums text-foreground">
        {value}
      </div>
      {sub && <div className="mt-1 truncate text-xs text-muted-foreground">{sub}</div>}
    </div>
  );
}
