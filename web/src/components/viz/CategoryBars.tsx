import { pct } from "@/lib/format";
import { cn } from "@/lib/utils";

interface Series {
  id: string;
  label: string;
  color: string;
  value: number | null;
}

interface Group {
  key: string;
  label: string;
  series: Series[];
}

function patternClass(index: number): string | undefined {
  if (index === 1) return "bar-pattern-1";
  if (index >= 2) return "bar-pattern-2";
  return undefined;
}

/** Grouped horizontal bars with a top legend and non-colour pattern differentiation
 *  whenever two or more series are compared. */
export function CategoryBars({ groups }: { groups: Group[] }) {
  const multiSeries = groups.some((group) => group.series.length >= 2);
  const legend: Array<{ id: string; label: string; color: string; index: number }> = [];
  if (multiSeries) {
    const seen = new Set<string>();
    for (const group of groups) {
      group.series.forEach((s, index) => {
        if (!seen.has(s.id)) {
          seen.add(s.id);
          legend.push({ id: s.id, label: s.label, color: s.color, index });
        }
      });
    }
  }

  return (
    <div className="space-y-4">
      {multiSeries && legend.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs text-muted-foreground">
          {legend.map((item) => (
            <span key={item.id} className="inline-flex items-center gap-2">
              <span
                aria-hidden="true"
                className={cn("inline-block h-2 w-4 shrink-0 rounded-full", patternClass(item.index))}
                style={{ backgroundColor: item.color }}
              />
              <span className="font-mono text-xs">{item.label}</span>
            </span>
          ))}
        </div>
      )}
      {groups.map((group) => (
        <div
          key={group.key}
          role="img"
          aria-label={`${group.label}: ${group.series
            .map((s) => `${s.label} ${pct(s.value)}`)
            .join(", ")}`}
        >
          <div className="mb-1.5 text-xs font-medium text-muted-foreground">{group.label}</div>
          <div className="space-y-1.5">
            {group.series.map((s, index) =>
              s.value == null ? (
                <div key={s.id} className="font-mono text-xs tabular-nums text-faint">
                  {s.label}: {pct(s.value)}
                </div>
              ) : (
                <div key={s.id} className="flex items-center gap-3">
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-raised">
                    <div
                      data-bar
                      className={cn("h-full rounded-full", multiSeries && patternClass(index))}
                      title={`${s.label}: ${pct(s.value)}`}
                      style={{ width: `${Math.round(s.value * 1000) / 10}%`, background: s.color }}
                    />
                  </div>
                  <span className="w-10 shrink-0 text-right font-mono text-xs tabular-nums text-muted-foreground">
                    {pct(s.value)}
                  </span>
                </div>
              ),
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
