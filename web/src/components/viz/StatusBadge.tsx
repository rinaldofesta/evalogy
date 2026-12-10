import { Badge } from "@/components/ui/badge";
import { STATUS_COPY } from "@/copy";
import { cn } from "@/lib/utils";

export type RunLifecycle = keyof typeof STATUS_COPY;

const STYLE: Record<RunLifecycle, string> = {
  queued: "border-primary/45 bg-primary/10 text-primary",
  running: "border-primary/45 bg-primary/10 text-primary",
  completed: "border-line text-muted-foreground",
  failed: "border-destructive/45 bg-destructive/10 text-destructive",
  void: "border-destructive/45 bg-destructive/10 text-destructive",
  interrupted: "border-line-strong text-muted-foreground",
};

/** Lifecycle only: never carries verdict colour classes. */
export function StatusBadge({ status }: { status: RunLifecycle }) {
  return (
    <Badge variant="outline" className={cn(STYLE[status], (status === "queued" || status === "running") && "animate-pulse")}>
      {STATUS_COPY[status]}
    </Badge>
  );
}
