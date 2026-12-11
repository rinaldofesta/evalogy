import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { StatusBadge } from "./StatusBadge";

describe("StatusBadge", () => {
  it("names each lifecycle state", () => {
    const { rerender } = render(<StatusBadge status="running" />);
    expect(screen.getByText("running…")).toBeInTheDocument();
    rerender(<StatusBadge status="completed" />);
    expect(screen.getByText("finished")).toBeInTheDocument();
    rerender(<StatusBadge status="failed" />);
    expect(screen.getByText("failed")).toBeInTheDocument();
    rerender(<StatusBadge status="void" />);
    expect(screen.getByText("void")).toBeInTheDocument();
  });

  it("uses no verdict color classes", () => {
    const { container, rerender } = render(<StatusBadge status="running" />);
    const className = () => container.querySelector<HTMLElement>('[data-slot="badge"]')!.className;
    expect(className()).not.toMatch(/verdict-/);
    rerender(<StatusBadge status="completed" />);
    expect(className()).not.toMatch(/verdict-/);
    rerender(<StatusBadge status="failed" />);
    expect(className()).not.toMatch(/verdict-/);
  });
});
