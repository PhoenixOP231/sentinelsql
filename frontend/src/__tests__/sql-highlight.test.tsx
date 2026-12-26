import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { SqlCodeBlock, tokenizeSql } from "@/lib/sql-highlight";

describe("SQL syntax highlighter", () => {
  it("tokenizes keywords, functions, strings, numbers, params, and comments", () => {
    const sql =
      "SELECT COUNT(id), 'acme' AS label FROM orders WHERE tenant_id = :__sentinel_tenant_id AND amount > 100 -- end";
    const tokens = tokenizeSql(sql);

    const byType = (type: string) =>
      tokens.filter((t) => t.type === type).map((t) => t.value);

    expect(byType("keyword")).toContain("SELECT");
    expect(byType("keyword")).toContain("FROM");
    expect(byType("keyword")).toContain("WHERE");
    expect(byType("function")).toContain("COUNT");
    expect(byType("string")).toContain("'acme'");
    expect(byType("param")).toContain(":__sentinel_tenant_id");
    expect(byType("number")).toContain("100");
    expect(byType("comment")).toContain("-- end");
  });

  it("renders SQL safely without executing or injecting HTML (XSS protection)", () => {
    const malicious =
      "SELECT '<script>window.__xss=1</script><img src=x onerror=alert(1)>' AS payload;";
    const { container } = render(<SqlCodeBlock code={malicious} label="Untrusted" />);

    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(/<script>window\.__xss=1<\/script>/)).toBeInTheDocument();
  });

  it("renders line numbers and copy button", () => {
    const { container } = render(
      <SqlCodeBlock code={"SELECT id\nFROM orders"} label="Executed SQL" />
    );
    expect(screen.getByText("Executed SQL")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /copy sql/i })).toBeInTheDocument();
    const gutters = Array.from(
      container.querySelectorAll('span[aria-hidden="true"]')
    ).map((el) => el.textContent);
    expect(gutters).toEqual(["1", "2"]);
  });
});
