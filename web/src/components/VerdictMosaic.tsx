import { MOSAIC_COPY } from "@/copy";
import { cn } from "@/lib/utils";
import type { Report } from "@/types";

export type TileState = "pending" | "pass" | "fail";

/** Lay out repeats as rows so each failed epoch lands on its actual tile. */
export function tilesFrom(report: Report): TileState[] {
  const repeats = report.probes[0]?.epochs_total ?? report.header.k;
  return Array.from({ length: repeats }, (_, repeat) =>
    report.probes.map((probe) =>
      probe.failures.some((failure) => failure.epoch === repeat + 1) ? "fail" : "pass",
    ),
  ).flat();
}

interface VerdictMosaicProps {
  questions: number;
  repeats: number;
  /** One entry per tile, row-major. Omit while the run is in flight. */
  tiles?: TileState[];
  label?: string;
  size?: "md" | "lg";
}

const TILE: Record<TileState, string> = {
  pending: "mosaic-tile-pending",
  pass: "mosaic-tile-pass",
  fail: "mosaic-tile-fail",
};

/** One tile per answer — questions across, repeats down. */
export function VerdictMosaic({
  questions,
  repeats,
  tiles,
  label,
  size = "md",
}: VerdictMosaicProps): JSX.Element {
  const total = Math.max(0, questions) * Math.max(0, repeats);
  const col = size === "lg" ? 42 : 32;
  const states: TileState[] = Array.from(
    { length: total },
    (_, index) => tiles?.[index] ?? "pending",
  );

  return (
    <figure className="m-0">
      <div
        className="grid gap-1"
        style={{
          gridTemplateColumns: `repeat(${Math.max(1, questions)}, minmax(0, 1fr))`,
          maxWidth: `${Math.max(1, questions) * col}px`,
        }}
        role="img"
        aria-label={label ?? MOSAIC_COPY.aria(questions, repeats)}
      >
        {states.map((state, index) => (
          <span
            key={index}
            className={cn(
              "aspect-square rounded-[3px] border transition-colors duration-300 motion-reduce:transition-none",
              TILE[state],
            )}
          />
        ))}
      </div>
      <figcaption className="mt-3 font-mono text-xs tabular-nums text-faint">
        {tiles
          ? MOSAIC_COPY.resolved(
              states.filter((s) => s === "pass").length, total, questions, repeats)
          : MOSAIC_COPY.caption(questions, repeats, total)}
      </figcaption>
    </figure>
  );
}
