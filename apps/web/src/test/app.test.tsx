import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../app/App";
import { AuthProvider } from "../app/AuthContext";
import { ProjectForm } from "../modules/projects/ProjectForm";

const mockFetch = vi.fn();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderWithRouter(initialEntries: string[]) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>
  );
}

beforeEach(() => {
  mockFetch.mockReset();
  vi.stubGlobal("fetch", mockFetch);
});

describe("Authenticated routing and empty state", () => {
  it("redirects unauthenticated visitors from / to /login", async () => {
    mockFetch.mockResolvedValueOnce(jsonResponse({ detail: "Not authenticated." }, 401));
    renderWithRouter(["/"]);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /bluecarbon sentinel/i })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });

  it("renders empty project onboarding state when authenticated user has zero projects", async () => {
    mockFetch
      .mockResolvedValueOnce(
        jsonResponse({
          id: "u1",
          email: "asha@example.org",
          full_name: "Asha Nair",
          system_role: "USER",
          is_active: true,
          created_at: "2026-12-15T00:00:00Z",
        })
      )
      .mockResolvedValueOnce(jsonResponse({ items: [], total: 0, limit: 100, offset: 0 }));

    renderWithRouter(["/"]);

    await waitFor(() => {
      expect(screen.getByText(/register your first project/i)).toBeInTheDocument();
    });
    expect(screen.getByText("Asha Nair")).toBeInTheDocument();
  });

  it("displays API error banner when loading projects fails", async () => {
    mockFetch
      .mockResolvedValueOnce(
        jsonResponse({
          id: "u1",
          email: "asha@example.org",
          full_name: "Asha Nair",
          system_role: "USER",
          is_active: true,
          created_at: "2026-12-15T00:00:00Z",
        })
      )
      .mockResolvedValueOnce(jsonResponse({ detail: "Database unavailable" }, 503));

    renderWithRouter(["/"]);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Database unavailable");
    });
  });
});

describe("Login and Registration forms", () => {
  it("validates login form and surfaces backend authentication errors", async () => {
    const user = userEvent.setup();
    mockFetch
      .mockResolvedValueOnce(jsonResponse({ detail: "Not authenticated." }, 401))
      .mockResolvedValueOnce(jsonResponse({ detail: "Invalid email or password." }, 401));

    renderWithRouter(["/login"]);
    await waitFor(() => expect(screen.getByLabelText(/email address/i)).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /sign in/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/enter both your email/i);

    await user.type(screen.getByLabelText(/email address/i), "asha@example.org");
    await user.type(screen.getByLabelText(/password/i), "WrongPassword1");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password.");
    });
  });

  it("validates password confirmation on registration and submits valid payload", async () => {
    const user = userEvent.setup();
    mockFetch
      .mockResolvedValueOnce(jsonResponse({ detail: "Not authenticated." }, 401))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            id: "u2",
            email: "new@example.org",
            full_name: "Ravi Kumar",
            system_role: "USER",
            is_active: true,
            created_at: "2026-12-15T00:00:00Z",
          },
          201
        )
      )
      .mockResolvedValueOnce(
        jsonResponse({
          detail: "Login successful.",
          user: {
            id: "u2",
            email: "new@example.org",
            full_name: "Ravi Kumar",
            system_role: "USER",
            is_active: true,
            created_at: "2026-12-15T00:00:00Z",
          },
        })
      )
      .mockResolvedValueOnce(jsonResponse({ items: [], total: 0, limit: 100, offset: 0 }));

    renderWithRouter(["/register"]);
    await waitFor(() => expect(screen.getByLabelText(/full name/i)).toBeInTheDocument());

    await user.type(screen.getByLabelText(/full name/i), "Ravi Kumar");
    await user.type(screen.getByLabelText(/email address/i), "new@example.org");
    await user.type(screen.getByLabelText(/^password$/i), "StrongPass123");
    await user.type(screen.getByLabelText(/confirm password/i), "DifferentPass123");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/passwords do not match/i);

    await user.clear(screen.getByLabelText(/confirm password/i));
    await user.type(screen.getByLabelText(/confirm password/i), "StrongPass123");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(screen.getByText(/register your first project/i)).toBeInTheDocument();
    });
  });
});

describe("ProjectForm validation", () => {
  it("enforces paired coordinates, positive area, and submits valid data", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn().mockResolvedValue(undefined);

    render(<ProjectForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText(/project name/i), "Pichavaram Estuary");
    await user.type(screen.getByLabelText(/latitude/i), "11.43");
    await user.click(screen.getByRole("button", { name: /create project/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/both latitude and longitude/i);
    expect(onSubmit).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText(/longitude/i), "79.77");
    await user.type(screen.getByLabelText(/declared area/i), "0");
    await user.click(screen.getByRole("button", { name: /create project/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/greater than 0 hectares/i);

    await user.clear(screen.getByLabelText(/declared area/i));
    await user.type(screen.getByLabelText(/declared area/i), "125.5");
    await user.click(screen.getByRole("button", { name: /create project/i }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Pichavaram Estuary",
          ecosystem: "MANGROVE",
          country_code: "IN",
          latitude: 11.43,
          longitude: 79.77,
          area_ha: 125.5,
        })
      );
    });
  });
});
