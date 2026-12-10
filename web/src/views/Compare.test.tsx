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
    expect(await screen.findByText(/No reliable difference\. They disagree on 3 attempts/)).toBeInTheDocument();
    expect(api.compareRuns).toHaveBeenCalledWith("run-1", "b");
  });

  it("names the better run only when the paired test is significant", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue(withOverall({ a_wins: 0, b_wins: 9, discordant: 9, p_value: 0.004 }));
    view();
    expect(await screen.findByText("gpt is better. It wins 9 of the 9 attempts where the runs disagree.")).toBeInTheDocument();
  });

  it("warns when more than the intended dimension changed", async () => {
    vi.mocked(api.compareRuns).mockResolvedValue(comparisonFixture);
    view();
    expect(await screen.findByRole("status")).toHaveTextContent("Not a clean comparison: grader also differs.");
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
