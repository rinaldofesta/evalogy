import { conditionLabel } from "@/components/organisation/families";
import { Link, useNavigate } from "react-router-dom";
import { SplitBar, VerdictMark, percent } from "@/components/result";
import { STATUS_COPY } from "@/copy";
import { fmtTs, shortModel } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Run } from "@/types";

interface RunsTableProps {
  runs: Run[];
  selected?: string[];
  onToggle?: (id: string) => void;
  actions?: (run: Run) => React.ReactNode;
}

const TERMINAL_FAILURE = new Set<Run["status"]>(["failed", "interrupted", "void"]);

/** Dense, scannable list of runs: the verdict and pass^k with its interval carry each row. */
export function RunsTable({ runs, selected, onToggle, actions }: RunsTableProps) {
  const navigate = useNavigate();
  const selectable = Boolean(onToggle);

  return (
    <table className="w-full border-collapse text-[13px]">
      <thead>
        <tr className="border-b border-line text-left text-[12px] text-faint">
          {selectable && <th className="w-8 pb-2 font-normal"><span className="sr-only">select</span></th>}
          <th className="pb-2 font-normal">Model</th>
          <th className="pb-2 font-normal">Suite</th>
          <th className="pb-2 text-right font-normal">k</th>
          <th className="pb-2 pl-6 font-normal">Verdict</th>
          <th className="pb-2 text-right font-normal">pass^k</th>
          <th className="pb-2 pl-3 font-normal"><span className="sr-only">every time against on average</span></th>
          <th className="pb-2 text-right font-normal">Mean</th>
          <th className="pb-2 pl-6 font-normal">Date</th>
          {actions && <th className="pb-2"><span className="sr-only">actions</span></th>}
        </tr>
      </thead>
      <tbody>
        {runs.map((run) => {
          const verdict = run.verdict;
          const isSelected = selected?.includes(run.id) ?? false;
          return (
            <tr
              key={run.id}
              className={cn(
                "group cursor-pointer border-b border-line/70 transition-colors hover:bg-raised/60",
                isSelected && "bg-raised/80",
                run.archived && "text-muted-foreground",
              )}
              onClick={() => navigate(`/reports/${run.id}`)}
            >
              {selectable && (
                <td className="py-2.5" onClick={(event) => event.stopPropagation()}>
                  <input
                    type="checkbox"
                    aria-label={`select ${run.request.model} ${run.id}`}
                    className="size-3.5 accent-foreground"
                    checked={isSelected}
                    disabled={run.status !== "completed"}
                    onChange={() => onToggle?.(run.id)}
                  />
                </td>
              )}
              <td className="py-2.5 pr-4">
                <Link
                  to={`/reports/${run.id}`}
                  className="font-medium text-foreground hover:underline"
                  onClick={(event) => event.stopPropagation()}
                >
                  {shortModel(run.request.model)}
                </Link>
                {run.source === "bundled" && <span className="ml-2 text-[11px] text-faint">example</span>}
                {run.archived && <span className="ml-2 text-[11px] text-faint">archived</span>}
              </td>
              <td className="py-2.5 pr-4 text-muted-foreground">
                {run.request.suite}
                {run.request.condition && <span className="block text-[11px] text-faint">{conditionLabel(run.request.condition)}</span>}
              </td>
              <td className="py-2.5 text-right font-mono text-[12px] text-muted-foreground">{run.request.k}</td>
              <td className="py-2.5 pl-6">
                {verdict ? (
                  <VerdictMark verdict={verdict.label} />
                ) : (
                  <span className={cn(TERMINAL_FAILURE.has(run.status) ? "text-verdict-unreliable" : "text-muted-foreground")}>
                    {STATUS_COPY[run.status]}
                  </span>
                )}
              </td>
              <td className="py-2.5 text-right font-mono text-[13px] font-medium">
                {verdict ? percent(verdict.pass_k_rate) : ""}
              </td>
              <td className="py-2.5 pl-3">
                {verdict && <SplitBar passK={verdict.pass_k_rate} mean={verdict.mean_rate} />}
              </td>
              <td className="py-2.5 text-right font-mono text-[12px] text-muted-foreground">
                {verdict ? percent(verdict.mean_rate) : ""}
              </td>
              <td className="py-2.5 pl-6 font-mono text-[12px] whitespace-nowrap text-faint">{fmtTs(run.created_at)}</td>
              {actions && (
                <td className="py-2.5 pl-4 text-right whitespace-nowrap" onClick={(event) => event.stopPropagation()}>
                  <span className="opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                    {actions(run)}
                  </span>
                </td>
              )}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
