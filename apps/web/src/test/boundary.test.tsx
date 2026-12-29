import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProjectDetailPage } from "../modules/projects/ProjectDetailPage";

const mockFetch = vi.fn();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const SAMPLE_PROJECT = {
  id: "proj-1",
  name: "Sundarbans West Block",
  description: "Mangrove restoration monitoring area",
  ecosystem: "MANGROVE",
  country_code: "IN",
  state: "West Bengal",
  district: "South 24 Parganas",
  site_name: "Sagar Island",
  latitude: 21.72,
  longitude: 88.12,
  area_ha: 50.0,
  status: "DRAFT",
  created_by: "u1",
  my_role: "OWNER",
  created_at: "2026-12-15T00:00:00Z",
  updated_at: "2026-12-15T00:00:00Z",
};

const SAMPLE_MEMBERS = [
  {
    user_id: "u1",
    email: "owner@example.org",
    full_name: "Asha Nair",
    role: "OWNER",
    created_at: "2026-12-15T00:00:00Z",
  },
];

const BOUNDARY_V1 = {
  id: "b1",
  project_id: "proj-1",
  version: 1,
  geometry_type: "Polygon",
  geometry: {
    type: "Polygon",
    coordinates: [
      [
        [88.1, 21.7],
        [88.11, 21.7],
        [88.11, 21.71],
        [88.1, 21.71],
        [88.1, 21.7],
      ],
    ],
  },
  crs: "EPSG:4326",
  calculated_area_ha: 114.54,
  perimeter_m: 4283.4,
  measurement_method: "WGS84 geodesic (pyproj.Geod)",
  area_basis: "geometric_boundary_only",
  source: "geojson_upload",
  created_by: "u1",
  created_at: "2026-12-15T01:00:00Z",
};

const BOUNDARY_V2 = {
  ...BOUNDARY_V1,
  id: "b2",
  version: 2,
  geometry_type: "MultiPolygon",
  calculated_area_ha: 229.08,
  perimeter_m: 8566.8,
  created_at: "2026-12-15T02:00:00Z",
};

function renderProjectDetail() {
  return render(
    <MemoryRouter initialEntries={["/projects/proj-1"]}>
      <Routes>
        <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  mockFetch.mockReset();
  vi.stubGlobal("fetch", mockFetch);
});

describe("Project Geography and GeoJSON boundary UI", () => {
  it("renders boundary empty state, uploads GeoJSON, and shows validation errors", async () => {
    const user = userEvent.setup();
    mockFetch
      .mockResolvedValueOnce(jsonResponse(SAMPLE_PROJECT))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_MEMBERS))
      .mockResolvedValueOnce(jsonResponse({ project_id: "proj-1", current_version: null, ordering: "version_desc", items: [] }))
      // 1st upload attempt fails backend topology validation
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid geometry: Self-intersection at or near point 88.15 21.75." }, 422)
      )
      // 2nd upload attempt succeeds
      .mockResolvedValueOnce(jsonResponse(BOUNDARY_V1, 201))
      .mockResolvedValueOnce(
        jsonResponse({
          project_id: "proj-1",
          current_version: 1,
          ordering: "version_desc",
          items: [{ ...BOUNDARY_V1, is_current: true }],
        })
      );

    renderProjectDetail();

    await waitFor(() => {
      expect(screen.getByText(/no project boundary uploaded yet/i)).toBeInTheDocument();
    });

    const fileInput = screen.getByLabelText(/upload geojson boundary file/i);
    const badFile = new File(['{"type":"Polygon"}'], "invalid.geojson", {
      type: "application/geo+json",
    });
    await user.upload(fileInput, badFile);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/self-intersection/i);
    });

    const goodFile = new File([JSON.stringify(BOUNDARY_V1.geometry)], "valid.geojson", {
      type: "application/geo+json",
    });
    await user.upload(fileInput, goodFile);

    await waitFor(() => {
      expect(screen.getByText(/uploaded boundary version v1/i)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/114\.54\s*ha/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/geometric boundary only/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Polygon · EPSG:4326/i).length).toBeGreaterThanOrEqual(1);
  });

  it("displays boundary metadata and allows inspecting historical versions", async () => {
    const user = userEvent.setup();
    mockFetch
      .mockResolvedValueOnce(jsonResponse(SAMPLE_PROJECT))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_MEMBERS))
      .mockResolvedValueOnce(
        jsonResponse({
          project_id: "proj-1",
          current_version: 2,
          ordering: "version_desc",
          items: [
            { ...BOUNDARY_V2, is_current: true },
            { ...BOUNDARY_V1, is_current: false },
          ],
        })
      )
      .mockResolvedValueOnce(jsonResponse(BOUNDARY_V2))
      // Inspect v1
      .mockResolvedValueOnce(jsonResponse(BOUNDARY_V1));

    renderProjectDetail();

    await waitFor(() => {
      expect(screen.getAllByText(/229\.08\s*ha/i).length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getAllByText(/MultiPolygon · EPSG:4326/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("link", { name: /download geojson \(v2\)/i })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-1/boundary.geojson?version=2"
    );

    const inspectBtn = screen.getByRole("button", { name: /^inspect$/i });
    await user.click(inspectBtn);

    await waitFor(() => {
      expect(screen.getByText(/inspecting historical boundary/i)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/114\.54\s*ha/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("link", { name: /download geojson \(v1\)/i })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-1/boundary.geojson?version=1"
    );
  });
});
