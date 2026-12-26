import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import LoginPage from "@/app/login/page";

const replaceMock = vi.fn();
const demoLoginMock = vi.fn();
const loginMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: replaceMock,
    push: vi.fn(),
    refresh: vi.fn(),
  }),
}));

vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({
    user: null,
    loading: false,
    isLiveLlm: false,
    llmMode: "demo",
    activeProvider: "demo",
    demoAuthEnabled: true,
    login: loginMock,
    demoLogin: demoLoginMock,
    logout: vi.fn(),
    refreshMe: vi.fn(),
  }),
}));

vi.mock("@/components/theme-provider", () => ({
  useTheme: () => ({
    theme: "light",
    setTheme: vi.fn(),
    toggleTheme: vi.fn(),
  }),
}));

describe("LoginPage", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    replaceMock.mockReset();
    demoLoginMock.mockReset().mockResolvedValue({});
    loginMock.mockReset();
    fetchMock.mockReset();
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          enabled: true,
          tenants: ["acme_global", "nordic_retail"],
          accounts: [
            {
              email: "admin@acme.demo",
              display_name: "Acme Admin",
              role: "admin",
              tenant_id: "acme_global",
            },
            {
              email: "analyst@acme.demo",
              display_name: "Acme Analyst",
              role: "analyst",
              tenant_id: "acme_global",
            },
            {
              email: "viewer@acme.demo",
              display_name: "Acme Viewer",
              role: "viewer",
              tenant_id: "acme_global",
            },
          ],
        }),
        { status: 200, headers: { "content-type": "application/json" } }
      )
    );
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders demo mode notice, tenant switcher, and RBAC role restrictions without hardcoded passwords", async () => {
    render(<LoginPage />);

    expect(
      screen.getByText(/demo mode \(deterministic engine\)/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/masks salary, email, phone, card_last4/i)).toBeInTheDocument();
    expect(screen.getByText(/blocks employees, customers, payments/i)).toBeInTheDocument();

    const passwordInput = screen.getByLabelText(/password/i) as HTMLInputElement;
    expect(passwordInput.value).toBe("");

    await waitFor(() => {
      expect(screen.getByText("admin@acme.demo")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "nordic_retail" }));
    fireEvent.click(screen.getByRole("button", { name: /analyst/i }));

    await waitFor(() => {
      expect(demoLoginMock).toHaveBeenCalledWith("analyst", "nordic_retail");
    });
  });
});
