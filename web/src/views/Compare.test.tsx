import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { comparisonFixture, reportFixture, runFixture } from "@/test/fixtures";
import type { ComparisonResult } from "@/types";

vi.mock("@/api", () => ({ api: { getRun: vi.fn(), compareRuns: vi.fn() } }));
import { api } from "@/api";
import Compare from "./Compare";

const better = runFixture({
  id: "b",
  request: { ...runFixture().request, model: "openai/gpt" },
  report: { ...reportFixture, probes: reportFixture.probes.map((p) => p.probe_id === "p1" ? { ...p, epochs_passed: 3, pass_k: true, mean_pass: 1, failures: [] } : p) },
});
const view = () => render(
  <MemoryRouter initialEntries={["/compare?a=run-1&b=b"]}>
    <Routes><Route path="/compare" element={<Compare />} /></Routes>
  </MemoryRouter>,
);
const withOverall = (overall: Partial<ComparisonResult["overall"]>): ComparisonResult =>
  ({ ...comparisonFixture, compatible: true, unexpected_dimensions: [], overall: { ...comparisonFixture.overall, ...overall } });

afterEach(() => { cleanup(); vi.clearAllMocks(); });
beforeEach(() => {
  vi.mocked(api.getRun).mockImplementation(async (id) => (id === "b" ? better : runFixture()));
});

describe("Compare", () => {
  it("says there is no reliable difference when the paired test is not significant", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ p_value: 0.25 }));
    view();
    expect(await screen.findByText(/No reliable difference\. They disagree on 3 paired attempts/)).toBeInTheDocument();
    expect(api.compareRuns).toHaveBeenCalledWith("run-1", "b", "model");
  });

  it("compares the condition, named by condition, when the same model ran with and without the ontology", async () => {
    vi.mocked(api.getRun).mockImplementation(async (id) => runFixture({
      id: id === "b" ? "b" : "run-1",
      request: { ...runFixture().request, condition: id === "b" ? "ontology" : "none" },
    }));
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ a_wins: 0, b_wins: 9, discordant: 9, p_value: 0.00001 }));
    view();
    expect(await screen.findByText("Ontology given to the agent passes more attempts: 9 of the 9 paired attempts where the runs disagree.")).toBeInTheDocument();
    expect(api.compareRuns).toHaveBeenCalledWith("run-1", "b", "condition");
    expect(screen.getAllByText("No help").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/^claude-sonnet-4 · starter · k=3$/)).toHaveLength(2);
    expect(screen.getByText(/the other failed, p < 0\.0001\./)).toBeInTheDocument();
  });

  it("does not call it a condition comparison when one run has no condition, as a hand-written suite run", async () => {
    vi.mocked(api.getRun).mockImplementation(async (id) => runFixture({
      id: id === "b" ? "b" : "run-1",
      request: { ...runFixture().request, condition: id === "b" ? "ontology" : null },
    }));
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ p_value: 0.25 }));
    view();
    await screen.findByText(/No reliable difference/);
    expect(api.compareRuns).toHaveBeenCalledWith("run-1", "b", "model");
    expect(screen.queryByText("No condition")).not.toBeInTheDocument();
  });

  it("compares the seed when two runs of one model differ only in seed", async () => {
    vi.mocked(api.getRun).mockImplementation(async (id) => runFixture({
      id: id === "b" ? "b" : "run-1",
      request: { ...runFixture().request, seed: id === "b" ? 1 : 0 },
    }));
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ p_value: 0.25 }));
    view();
    await screen.findByText(/No reliable difference/);
    expect(api.compareRuns).toHaveBeenCalledWith("run-1", "b", "seed");
  });

  it("shows each run's condition when different models are compared", async () => {
    vi.mocked(api.getRun).mockImplementation(async (id) => (id === "b"
      ? { ...better, request: { ...better.request, condition: "ontology" } }
      : runFixture({ request: { ...runFixture().request, condition: "ontology" } })));
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ p_value: 0.25 }));
    view();
    await screen.findByText(/No reliable difference/);
    expect(api.compareRuns).toHaveBeenCalledWith("run-1", "b", "model");
    expect(screen.getAllByText("starter · Ontology given to the agent · k=3")).toHaveLength(2);
  });

  it("names the better run only when the paired test is significant", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ a_wins: 0, b_wins: 9, discordant: 9, p_value: 0.004 }));
    view();
    expect(await screen.findByText("gpt passes more attempts: 9 of the 9 paired attempts where the runs disagree.")).toBeInTheDocument();
  });

  it("names no winner when the runs differ in more than the intended dimension", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue({
      ...comparisonFixture, overall: { ...comparisonFixture.overall, a_wins: 0, b_wins: 6, discordant: 6, p_value: 0.03125 },
    });
    view();
    expect(await screen.findByText(/^Not comparable: grader also differs\./)).toBeInTheDocument();
    expect(screen.queryByText(/passes more attempts/)).not.toBeInTheDocument();
  });

  it("says plainly when the compared dimension did not change", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue({
      ...comparisonFixture, unexpected_dimensions: ["condition", "model did not change"],
    });
    view();
    expect(await screen.findByText(/^Not comparable: condition also differs, and the model did not change\./)).toBeInTheDocument();
  });

  it("says there is nothing to compare when no question and attempt is shared", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ matched: 0, discordant: 0, a_wins: 0, b_wins: 0, both_pass: 0, both_fail: 0 }));
    view();
    expect(await screen.findByText(/^Nothing to compare/)).toBeInTheDocument();
  });

  it("keeps a question whose attempts swapped outcome, marked as swapped", async () => {
    const swap = (failEpoch: number) => (p: (typeof reportFixture.probes)[number]) => p.probe_id === "p1"
      ? { ...p, epochs_total: 2, epochs_passed: 1, pass_k: false, mean_pass: 0.5,
          failures: [{ ...(reportFixture.probes.flatMap((q) => q.failures)[0]), epoch: failEpoch }] }
      : p;
    vi.mocked(api.getRun).mockImplementation(async (id) => runFixture({
      id: id === "b" ? "b" : "run-1",
      report: { ...reportFixture, probes: reportFixture.probes.map(swap(id === "b" ? 1 : 2)) },
    }));
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({}));
    view();
    expect(await screen.findByRole("link", { name: "p1" })).toBeInTheDocument();
    expect(screen.getByText("⇄ swapped")).toBeInTheDocument();
  });

  it("lists only questions whose passed attempts changed, linked to the candidate's report", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({}));
    view();
    const link = await screen.findByRole("link", { name: "p1" });
    expect(link).toHaveAttribute("href", "/reports/b?q=p1");
    expect(screen.getByText("▲ better")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "p2" })).not.toBeInTheDocument();
  });
});
