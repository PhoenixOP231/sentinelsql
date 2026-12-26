import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ChartPanel } from "@/components/workspace/chart-panel";

describe("ChartPanel", () => {
  it("defaults to chart_recommendation.recommended and allows switching chart types", () => {
    const { container } = render(
      <ChartPanel
        columns={["month", "revenue"]}
        columnTypes={{ month: "TEXT", revenue: "REAL" }}
        rows={[
          { month: "2026-01", revenue: 12000 },
          { month: "2026-02", revenue: 15500 },
        ]}
        recommendation={{
          recommended: "line",
          x_key: "month",
          y_keys: ["revenue"],
          reason: "Time-series trend detected.",
        }}
      />
    );

    expect(container.querySelector('[data-chart-type="line"]')).toBeInTheDocument();
    expect(screen.getByText(/Recommended: line/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^line$/i })).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    fireEvent.click(screen.getByRole("button", { name: /^bar$/i }));
    expect(container.querySelector('[data-chart-type="bar"]')).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^bar$/i })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
  });

  it("renders empty state when no numeric columns exist", () => {
    render(
      <ChartPanel
        columns={["name", "status"]}
        columnTypes={{ name: "TEXT", status: "TEXT" }}
        rows={[{ name: "Widget", status: "active" }]}
        recommendation={{ recommended: "table" }}
      />
    );

    expect(
      screen.getByText(/chart unavailable for this result shape/i)
    ).toBeInTheDocument();
  });
});
