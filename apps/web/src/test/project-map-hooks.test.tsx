import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ProjectMap } from "../components/ProjectMap";
import type { Project } from "../types/api";

const EMPTY_PROJECTS: Project[] = [];

const SAMPLE_PROJECT: Project = {
  id: "proj-1",
  name: "Ansure Creek Mangrove Monitoring Pilot",
  description: "Provisional research site",
  ecosystem: "MANGROVE",
  country_code: "IN",
  state: "Maharashtra",
  district: "Ratnagiri",
  site_name: "Ansure Creek",
  latitude: 16.5654,
  longitude: 73.3691,
  area_ha: null,
  status: "DRAFT",
  created_by: "user-1",
  my_role: "OWNER",
  created_at: "2026-12-26T00:00:00Z",
  updated_at: "2026-12-26T00:00:00Z",
};

const NO_COORDS_PROJECT: Project = {
  ...SAMPLE_PROJECT,
  id: "proj-2",
  name: "Unmapped Draft",
  latitude: null,
  longitude: null,
};

describe("ProjectMap hook-order stability", () => {
  it("transitions cleanly from empty/loading to mapped data and back without hook-order errors", () => {
    const { rerender } = render(<ProjectMap projects={EMPTY_PROJECTS} />);
    expect(
      screen.getByText(/No project boundary or coordinates recorded yet/i)
    ).toBeInTheDocument();

    // Transition: empty -> project with coordinates
    rerender(<ProjectMap projects={[SAMPLE_PROJECT]} />);
    expect(screen.getByTestId("project-map-canvas")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Zoom to area/i })).toBeInTheDocument();

    // Transition: mapped -> unmapped project
    rerender(<ProjectMap projects={[NO_COORDS_PROJECT]} />);
    expect(
      screen.getByText(/No project boundary or coordinates recorded yet/i)
    ).toBeInTheDocument();

    // Transition: unmapped -> mapped again
    rerender(<ProjectMap projects={[SAMPLE_PROJECT]} />);
    expect(screen.getByTestId("project-map-canvas")).toBeInTheDocument();
  });
});
