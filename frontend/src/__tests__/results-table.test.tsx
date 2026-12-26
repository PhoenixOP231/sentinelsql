import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ResultsTable } from "@/components/workspace/results-table";

const SAMPLE_ROWS = [
  { region: "West", revenue: 45000, notes: null },
  { region: "East", revenue: 82000, notes: "Peak quarter" },
  { region: "North", revenue: 19000, notes: "New launch" },
];

describe("ResultsTable", () => {
  it("renders rows, NULL pill, and sorts numerically when header clicked", () => {
    render(
      <ResultsTable
        columns={["region", "revenue", "notes"]}
        columnTypes={{ region: "TEXT", revenue: "REAL", notes: "TEXT" }}
        rows={SAMPLE_ROWS}
        rowCount={3}
        truncated={false}
        canExport={true}
        onExport={vi.fn()}
      />
    );

    expect(screen.getByText("NULL")).toBeInTheDocument();

    const sortBtn = screen.getByRole("button", { name: /revenue/i });
    fireEvent.click(sortBtn);

    const rowsAfterAsc = screen.getAllByRole("row").slice(1);
    expect(rowsAfterAsc[0]).toHaveTextContent("North");
    expect(rowsAfterAsc[2]).toHaveTextContent("East");

    fireEvent.click(sortBtn);
    const rowsAfterDesc = screen.getAllByRole("row").slice(1);
    expect(rowsAfterDesc[0]).toHaveTextContent("East");
  });

  it("filters rows via global search input", () => {
    render(
      <ResultsTable
        columns={["region", "revenue", "notes"]}
        columnTypes={{ region: "TEXT", revenue: "REAL", notes: "TEXT" }}
        rows={SAMPLE_ROWS}
        rowCount={3}
        truncated={false}
        canExport={true}
        onExport={vi.fn()}
      />
    );

    const search = screen.getByLabelText(/filter result rows/i);
    fireEvent.change(search, { target: { value: "Peak" } });

    expect(screen.getByText("East")).toBeInTheDocument();
    expect(screen.queryByText("West")).not.toBeInTheDocument();
    expect(screen.queryByText("North")).not.toBeInTheDocument();
  });

  it("hides export buttons and shows restriction badge when canExport is false", () => {
    render(
      <ResultsTable
        columns={["region", "revenue"]}
        columnTypes={{ region: "TEXT", revenue: "REAL" }}
        rows={SAMPLE_ROWS}
        rowCount={3}
        truncated={true}
        canExport={false}
      />
    );

    expect(screen.queryByRole("button", { name: /export csv/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /export json/i })).not.toBeInTheDocument();
    expect(screen.getByText(/export restricted/i)).toBeInTheDocument();
    expect(screen.getByText(/truncated at limit/i)).toBeInTheDocument();
  });
});
