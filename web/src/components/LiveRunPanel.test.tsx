import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { runFixture } from "@/test/fixtures";

vi.mock("@/api", () => ({ api: { watchRun: vi.fn(), getRun: vi.fn() } }));
import { api } from "@/api";
import { LiveRunPanel } from "./LiveRunPanel";

afterEach(() => { cleanup(); vi.clearAllMocks(); });
class FakeSource { onmessage: ((event: { data: string }) => void) | null = null; onerror: (() => void) | null = null; close = vi.fn(); }

describe("LiveRunPanel", () => {
  it("shows the diagnostic when a live run becomes void", async () => {
    const source = new FakeSource();
    const run = runFixture({ status: "void", error: "Void run: output truncated", report: null, verdict: null });
    vi.mocked(api.watchRun).mockReturnValue(source as unknown as EventSource);
    vi.mocked(api.getRun).mockResolvedValue(run);
    render(<MemoryRouter><LiveRunPanel jobId={run.id} questions={2} repeats={3} model={run.request.model} suite={run.request.suite} /></MemoryRouter>);
    act(() => source.onmessage?.({ data: JSON.stringify({ status: run.status, error: run.error }) }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Void run: output truncated");
    expect(screen.getByText("void")).toBeInTheDocument();
  });

  it("shows status and the fixed run size while running, then hands the finished run to its owner", async () => {
    const source = new FakeSource();
    const onTerminal = vi.fn();
    vi.mocked(api.watchRun).mockReturnValue(source as unknown as EventSource);
    vi.mocked(api.getRun).mockResolvedValue(runFixture());
    render(<MemoryRouter><LiveRunPanel jobId="run-1" questions={2} repeats={3} model="anthropic/test" suite="starter" onTerminal={onTerminal} /></MemoryRouter>);
    expect(screen.getByText("running…")).toBeInTheDocument();
    expect(screen.getByText(/2 questions × 3 attempts = 6 answers/)).toBeInTheDocument();
    act(() => source.onmessage?.({ data: JSON.stringify({ status: "completed", error: null }) }));
    await waitFor(() => expect(onTerminal).toHaveBeenCalledWith(expect.objectContaining({ id: "run-1", status: "completed" })));
  });
});
