import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../app/App";
import { AuthProvider } from "../app/AuthContext";

const mockFetch = vi.fn();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const SAMPLE_USER = {
  id: "u1",
  email: "owner@example.org",
  full_name: "Asha Nair",
  system_role: "USER",
  is_active: true,
  created_at: "2026-12-15T00:00:00Z",
};

const SAMPLE_PROJECT = {
  id: "proj-ansure",
  name: "Ansure Creek Mangrove Monitoring",
  description: "Ansure Creek, Ratnagiri provisional study area",
  ecosystem: "MANGROVE",
  country_code: "IN",
  state: "Maharashtra",
  district: "Ratnagiri",
  site_name: "Ansure Creek",
  latitude: 16.576,
  longitude: 73.384,
  area_ha: null,
  status: "ACTIVE",
  created_by: "u1",
  my_role: "OWNER",
  created_at: "2026-12-15T00:00:00Z",
  updated_at: "2026-12-15T00:00:00Z",
};

const SAMPLE_BOUNDARY = {
  id: "bnd-1",
  project_id: "proj-ansure",
  version: 1,
  geometry_type: "Polygon",
  geometry: {
    type: "Polygon",
    coordinates: [
      [
        [73.362, 16.564],
        [73.406, 16.564],
        [73.406, 16.588],
        [73.362, 16.588],
        [73.362, 16.564],
      ],
    ],
  },
  crs: "EPSG:4326",
  calculated_area_ha: 1247.18,
  perimeter_m: 14703.47,
  measurement_method: "WGS84 geodesic (pyproj.Geod)",
  area_basis: "geometric_boundary_only",
  source: "geojson_upload",
  created_by: "u1",
  created_at: "2026-12-15T01:00:00Z",
};

const SAMPLE_SEARCH = {
  project_id: "proj-ansure",
  boundary_version: 1,
  provider: "aws_earth_search",
  collection: "sentinel-2-l2a",
  total_found: 2,
  items: [
    {
      provenance_class: "OBSERVED",
      item_id: "S2B_43QCU_20231230_0_L2A",
      collection: "sentinel-2-l2a",
      provider: "aws_earth_search",
      platform: "sentinel-2b",
      acquired_at: "2023-12-30T05:44:10Z",
      cloud_cover_pct: 0.01,
      aoi_overlap_pct: 100.0,
      processing_baseline: "05.10",
      mgrs_tile: "43QCU",
      epsg: 32643,
      license: "CC-BY-SA-3.0 / Copernicus",
      attribution: "Contains modified Copernicus Sentinel data",
      source_reference: "aws:sentinel-2-l2a/S2B_43QCU_20231230_0_L2A",
      available_bands: ["blue", "green", "red", "nir", "swir16", "scl"],
      assets: [],
      usable_for_ecowatch: true,
      missing_required_bands: [],
    },
    {
      provenance_class: "OBSERVED",
      item_id: "S2B_43QCU_20251229_0_L2A",
      collection: "sentinel-2-l2a",
      provider: "aws_earth_search",
      platform: "sentinel-2b",
      acquired_at: "2025-12-29T05:44:24Z",
      cloud_cover_pct: 0.01,
      aoi_overlap_pct: 100.0,
      processing_baseline: "05.11",
      mgrs_tile: "43QCU",
      epsg: 32643,
      license: "CC-BY-SA-3.0 / Copernicus",
      attribution: "Contains modified Copernicus Sentinel data",
      source_reference: "aws:sentinel-2-l2a/S2B_43QCU_20251229_0_L2A",
      available_bands: ["blue", "green", "red", "nir", "swir16", "scl"],
      assets: [],
      usable_for_ecowatch: true,
      missing_required_bands: [],
    },
  ],
};

const COMPLETED_RUN = {
  id: "run-1",
  project_id: "proj-ansure",
  boundary_id: "bnd-1",
  boundary_version: 1,
  created_by: "u1",
  status: "COMPLETED",
  provider: "aws_earth_search",
  stac_collection: "sentinel-2-l2a",
  t1_item_id: "S2B_43QCU_20231230_0_L2A",
  t2_item_id: "S2B_43QCU_20251229_0_L2A",
  t1_acquired_at: "2023-12-30T05:44:10Z",
  t2_acquired_at: "2025-12-29T05:44:24Z",
  analysis_crs: "EPSG:32643",
  output_resolution_m: 20,
  max_cloud_cover: 15,
  cloud_mask_method: "SCL_CLASSES_4_5_6_7_11",
  model_status: "UNAVAILABLE_MISSING_INPUTS",
  manifest_sha256: "1aa7851ee18e84ac477cf1ae370fda26e1fefe04e3158271e2595c55d1965356",
  created_at: "2026-12-22T18:20:00Z",
  started_at: "2026-12-22T18:20:01Z",
  completed_at: "2026-12-22T18:21:00Z",
  t1_metadata: SAMPLE_SEARCH.items[0],
  t2_metadata: SAMPLE_SEARCH.items[1],
  results: {
    analysis_crs: "EPSG:32643",
    output_resolution_m: 20,
    grid_dimensions: { width: 237, height: 136 },
    overlay_coordinates: [
      [73.361723, 16.588418],
      [73.406343, 16.588418],
      [73.406343, 16.563494],
      [73.361723, 16.563494],
    ],
    t1: {
      provenance_class: "DERIVED",
      aoi_valid_fraction: 0.9984,
      aoi_total_pixels: 31177,
      valid_pixel_count: 31127,
      masked_pixel_count: 50,
      scl_class_counts: { "4": 13697, "5": 14905, "6": 1964 },
      ndvi: {
        valid_pixel_count: 28578,
        masked_pixel_count: 2599,
        aoi_total_pixels: 31177,
        aoi_valid_fraction: 0.9166,
        valid_area_ha: 1143.12,
        min: 0.147,
        max: 1.0,
        mean: 0.9436,
        median: 1.0,
        p10: 0.7251,
        p90: 1.0,
        std: 0.1377,
      },
      ndmi: {
        valid_pixel_count: 28824,
        masked_pixel_count: 2353,
        aoi_total_pixels: 31177,
        aoi_valid_fraction: 0.9245,
        valid_area_ha: 1152.96,
        min: -1.0,
        max: 1.0,
        mean: -0.1059,
        median: -0.1382,
        p10: -0.6458,
        p90: 0.4352,
        std: 0.4463,
      },
    },
    t2: {
      provenance_class: "DERIVED",
      aoi_valid_fraction: 0.9978,
      aoi_total_pixels: 31177,
      valid_pixel_count: 31108,
      masked_pixel_count: 69,
      scl_class_counts: { "4": 13548, "5": 14900, "6": 1998 },
      ndvi: {
        valid_pixel_count: 28752,
        masked_pixel_count: 2425,
        aoi_total_pixels: 31177,
        aoi_valid_fraction: 0.9222,
        valid_area_ha: 1150.08,
        min: 0.1665,
        max: 1.0,
        mean: 0.9244,
        median: 1.0,
        p10: 0.629,
        p90: 1.0,
        std: 0.1613,
      },
      ndmi: {
        valid_pixel_count: 28804,
        masked_pixel_count: 2373,
        aoi_total_pixels: 31177,
        aoi_valid_fraction: 0.9239,
        valid_area_ha: 1152.16,
        min: -1.0,
        max: 1.0,
        mean: 0.0091,
        median: 0.0088,
        p10: -0.5958,
        p90: 0.5484,
        std: 0.4622,
      },
    },
    change: {
      provenance_class: "DERIVED",
      classification_note: "Spectral condition change, not verified mangrove extent change.",
      change_threshold_convention: 0.05,
      threshold_convention_note:
        "Pixels with |ΔI| > 0.05 are grouped as positive/negative spectral condition change.",
      compared_valid_pixels: 31102,
      compared_area_ha: 1244.08,
      compared_aoi_fraction: 0.9976,
      ndvi_change: {
        compared_valid_pixels: 28468,
        compared_area_ha: 1138.72,
        compared_aoi_fraction: 0.9131,
        mean_delta: -0.018,
        median_delta: 0.0,
        p10_delta: -0.141,
        p90_delta: 0.0,
        positive_change_area_ha: 80.28,
        negative_change_area_ha: 173.04,
        stable_area_ha: 885.4,
      },
      ndmi_change: {
        compared_valid_pixels: 28745,
        compared_area_ha: 1149.8,
        compared_aoi_fraction: 0.922,
        mean_delta: 0.1132,
        median_delta: 0.1151,
        p10_delta: -0.0214,
        p90_delta: 0.234,
        positive_change_area_ha: 873.72,
        negative_change_area_ha: 90.32,
        stable_area_ha: 185.76,
      },
    },
    gmw_reference: {
      provenance_class: "REFERENCE_PRODUCT",
      dataset_name: "Global Mangrove Watch",
      dataset_release: "v4.1.12",
      doi: "10.5281/zenodo.21346457",
      license: "CC-BY-4.0",
      source_resolution_m: 30,
      comparison_grid_crs: "EPSG:32643",
      comparison_grid_resolution_m: 30,
      year_t1: 2023,
      year_t2: 2025,
      interpretation_label: "GMW-reported mapped extent and mapped extent transitions.",
      mapped_extent_2023_ha: 23.4,
      mapped_extent_2025_ha: 24.3,
      intersection_persistent_ha: 23.4,
      product_mapped_gain_ha: 0.9,
      product_mapped_loss_ha: 0.0,
      geodesic_vector_summary: {
        year_t1_ha: 23.2407,
        year_t2_ha: 24.2695,
        net_geodesic_delta_ha: 1.0288,
      },
    },
    mangrove_stratified: {
      provenance_class: "DERIVED",
      comparison_grid_crs: "EPSG:32643",
      comparison_grid_resolution_m: 30,
      resampling_details: {},
      strata: {
        persistent_mangrove: {
          stratum_total_pixels: 260,
          stratum_area_ha: 23.4,
          interpretation_note: "Persistent mapped mangrove",
          t1: { valid_pixel_count: 258, valid_area_ha: 23.22, missing_observation_fraction: 0.0077, ndvi_mean: 0.72, ndvi_median: 0.74, ndvi_std: 0.08, ndmi_mean: 0.25, ndmi_median: 0.26, ndmi_std: 0.07 },
          t2: { valid_pixel_count: 259, valid_area_ha: 23.31, missing_observation_fraction: 0.0038, ndvi_mean: 0.74, ndvi_median: 0.75, ndvi_std: 0.07, ndmi_mean: 0.29, ndmi_median: 0.30, ndmi_std: 0.07 },
          temporal_delta: { valid_pixel_count: 257, valid_area_ha: 23.13, missing_observation_fraction: 0.0115, ndvi_mean_delta: 0.02, ndvi_median_delta: 0.015, ndvi_std_delta: 0.03, ndmi_mean_delta: 0.04, ndmi_median_delta: 0.04, ndmi_std_delta: 0.03 },
        },
        non_mangrove_terrestrial: {
          stratum_total_pixels: 12000,
          stratum_area_ha: 1080.0,
          interpretation_note: "Non-mangrove terrestrial",
          t1: { valid_pixel_count: 11800, valid_area_ha: 1062.0, missing_observation_fraction: 0.0167, ndvi_mean: 0.45, ndvi_median: 0.42, ndvi_std: 0.22, ndmi_mean: -0.08, ndmi_median: -0.10, ndmi_std: 0.19 },
          t2: { valid_pixel_count: 11750, valid_area_ha: 1057.5, missing_observation_fraction: 0.0208, ndvi_mean: 0.46, ndvi_median: 0.44, ndvi_std: 0.21, ndmi_mean: -0.02, ndmi_median: -0.03, ndmi_std: 0.20 },
          temporal_delta: { valid_pixel_count: 11680, valid_area_ha: 1051.2, missing_observation_fraction: 0.0267, ndvi_mean_delta: 0.01, ndvi_median_delta: 0.01, ndvi_std_delta: 0.05, ndmi_mean_delta: 0.06, ndmi_median_delta: 0.06, ndmi_std_delta: 0.05 },
        },
      },
    },
  },
  model_info: {
    provenance_class: "MODEL_DERIVED",
    status: "UNAVAILABLE_MISSING_INPUTS",
    model_name: "BlueCarbon-AI v2",
    arch: "Unet",
    encoder: "resnet34",
    checkpoint_filename: "bluecarbon_v2.pt",
    checkpoint_sha256: "b486a9f010ef6a2431220a5e0fe053978aab265c7b127d614dbae28d5729ae69",
    required_feature_count: 25,
    required_features: ["B2", "B4", "B8", "B11", "ELEV", "TIDAL", "S1_VV"],
    missing_features: ["ELEV", "TIDAL", "S1_VV"],
    missing_input_groups: {
      ELEV: "NASADEM 30m elevation layer",
      TIDAL: "Murray et al. (2022) tidal wetland probability layer",
      SENTINEL_1_SAR: "Sentinel-1 C-band GRD dual-pol backscatter",
    },
    reason:
      "Inherited U-Net (resnet34) checkpoint requires 25 aligned features including NASADEM elevation, Murray tidal probability, and Sentinel-1 SAR.",
  },
  warnings: [
    "Tidal stage at satellite overpass (~05:44 UTC) can alter apparent vegetation/mudflat water exposure along intertidal fringes.",
  ],
  software_versions: { rasterio: "1.4.3", numpy: "2.2.3" },
  available_layers: [
    { key: "t1_truecolor", label: "t1 True Color", provenance_class: "OBSERVED", grid_resolution: "20m", has_geotiff: false },
    { key: "t1_ndvi", label: "t1 NDVI", provenance_class: "DERIVED", grid_resolution: "20m", has_geotiff: true },
    { key: "change_ndvi", label: "ΔNDVI (t2 - t1)", provenance_class: "DERIVED", grid_resolution: "20m", has_geotiff: true },
    { key: "reference_gmw_2025", label: "GMW 2025 Extent (30m)", provenance_class: "REFERENCE_PRODUCT", grid_resolution: "30m", has_geotiff: true },
    { key: "mangrove_t2_ndvi", label: "Mangrove t2 NDVI (30m)", provenance_class: "DERIVED", grid_resolution: "30m", has_geotiff: true },
  ],
  report_available: true,
  manifest_available: true,
  error_message: null,
};

function renderEcoWatch() {
  return render(
    <MemoryRouter initialEntries={["/projects/proj-ansure/ecowatch"]}>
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

describe("EcoWatch Satellite Monitoring UI", () => {
  it("explains when no GeoJSON boundary has been uploaded yet", async () => {
    mockFetch
      .mockResolvedValueOnce(jsonResponse(SAMPLE_USER))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_PROJECT))
      .mockResolvedValueOnce(jsonResponse({ detail: "No boundary uploaded." }, 404))
      .mockResolvedValueOnce(jsonResponse([]));

    renderEcoWatch();

    await waitFor(() => {
      expect(screen.getByText(/geojson boundary required for ecowatch/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("link", { name: /upload project boundary/i })).toHaveAttribute(
      "href",
      "/projects/proj-ansure"
    );
  });

  it("handles acquisition discovery (including empty result), runs analysis, switches layers, and verifies manifest", async () => {
    const user = userEvent.setup();
    mockFetch
      .mockResolvedValueOnce(jsonResponse(SAMPLE_USER))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_PROJECT))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_BOUNDARY))
      .mockResolvedValueOnce(jsonResponse([]))
      // 1st search: 0 results
      .mockResolvedValueOnce(
        jsonResponse({
          project_id: "proj-ansure",
          boundary_version: 1,
          provider: "aws_earth_search",
          collection: "sentinel-2-l2a",
          total_found: 0,
          items: [],
        })
      )
      // 2nd search: 2 real scenes
      .mockResolvedValueOnce(jsonResponse(SAMPLE_SEARCH))
      // Run analysis
      .mockResolvedValueOnce(jsonResponse(COMPLETED_RUN, 201))
      // Reload runs list
      .mockResolvedValueOnce(jsonResponse([COMPLETED_RUN]))
      // ModelAssessmentSection mounts -> eligibility + field references list
      .mockResolvedValueOnce(
        jsonResponse({
          project_id: "proj-ansure",
          status: "LOCAL_FIELD_VALIDATION_UNAVAILABLE",
          total_records: 0,
          unreviewed_count: 0,
          reviewed_eligible_count: 0,
          reviewed_excluded_count: 0,
          field_visit_count: 0,
          desk_interpretation_count: 0,
          eligible_for_formal_validation: false,
          note: "No field-reference observations imported.",
        })
      )
      .mockResolvedValueOnce(jsonResponse([]))
      // Verify evidence integrity
      .mockResolvedValueOnce(
        jsonResponse({
          run_id: "run-1",
          verified: true,
          manifest_sha256_expected: COMPLETED_RUN.manifest_sha256,
          manifest_sha256_actual: COMPLETED_RUN.manifest_sha256,
          manifest_intact: true,
          checked_at: "2026-12-22T18:22:00Z",
          total_artifacts: 31,
          valid_artifacts: 31,
          missing_artifacts: [],
          mismatched_artifacts: [],
          artifacts: [],
        })
      );

    renderEcoWatch();

    await waitFor(() => {
      expect(screen.getByText(/sentinel-2 l2a acquisition discovery/i)).toBeInTheDocument();
    });

    const searchBtn = screen.getByRole("button", { name: /search sentinel-2 l2a/i });
    await user.click(searchBtn);

    await waitFor(() => {
      expect(screen.getByText(/no sentinel-2 l2a acquisitions matched/i)).toBeInTheDocument();
    });

    await user.click(searchBtn);

    await waitFor(() => {
      expect(screen.getAllByText("S2B_43QCU_20231230_0_L2A").length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getAllByText("S2B_43QCU_20251229_0_L2A").length).toBeGreaterThanOrEqual(1);

    const runBtn = screen.getByRole("button", { name: /run ecowatch spectral analysis/i });
    await user.click(runBtn);

    await waitFor(() => {
      expect(
        screen.getByText(/spectral condition change, not verified mangrove extent change\./i)
      ).toBeInTheDocument();
    });

    // Check provenances, stats, GMW reference section, stratified table, and model status
    expect(screen.getAllByText("OBSERVED").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("DERIVED").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("REFERENCE_PRODUCT")).toBeInTheDocument();
    expect(screen.getByText(/global mangrove watch v4\.1\.12/i)).toBeInTheDocument();
    expect(screen.getByText(/persistent mangrove \(2023∩2025\)/i)).toBeInTheDocument();
    expect(screen.getAllByText("MODEL_DERIVED").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("UNAVAILABLE_MISSING_INPUTS")).toBeInTheDocument();
    expect(screen.getByText(/-0\.0180/)).toBeInTheDocument();
    expect(screen.getByText(/0\.1132/)).toBeInTheDocument();

    // Switch map raster overlay layers (including GMW reference) & confirm download links
    await user.click(screen.getByRole("button", { name: /gmw 2025 extent \(30m\)/i }));
    expect(screen.getByText(/gmw v4\.1\.12 mapped mangrove extent \(2025\)/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /t1 true color/i }));
    expect(screen.getByText(/scaled sentinel-2 l2a rgb composite/i)).toBeInTheDocument();

    expect(screen.getByRole("link", { name: /download pdf report/i })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-ansure/ecowatch/runs/run-1/report.pdf"
    );
    expect(screen.getByRole("link", { name: /download evidence manifest/i })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-ansure/ecowatch/runs/run-1/manifest"
    );

    await user.click(screen.getByRole("button", { name: /verify evidence integrity/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/integrity verified: 31 \/ 31 evidence artifacts match sha-256\./i)
      ).toBeInTheDocument();
    });
  });

  it("renders failed monitoring run error message clearly", async () => {
    mockFetch
      .mockResolvedValueOnce(jsonResponse(SAMPLE_USER))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_PROJECT))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_BOUNDARY))
      .mockResolvedValueOnce(
        jsonResponse([
          {
            ...COMPLETED_RUN,
            status: "FAILED",
            results: null,
            available_layers: [],
            report_available: false,
            manifest_available: false,
          },
        ])
      )
      .mockResolvedValueOnce(
        jsonResponse({
          ...COMPLETED_RUN,
          status: "FAILED",
          results: null,
          available_layers: [],
          report_available: false,
          manifest_available: false,
          error_message: "Upstream STAC asset timeout while clipping B11.",
        })
      );

    renderEcoWatch();

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Monitoring run failed: Upstream STAC asset timeout while clipping B11."
      );
    });
  });

  it("renders completed exploratory U-Net class summary, GMW comparison, and readiness matrix", async () => {
    const user = userEvent.setup();
    const unetCompletedRun = {
      ...COMPLETED_RUN,
      model_status: "COMPLETED",
      results: {
        ...COMPLETED_RUN.results,
        model_overlay_coordinates: COMPLETED_RUN.results.overlay_coordinates,
      },
      available_layers: [
        ...COMPLETED_RUN.available_layers,
        {
          key: "model_habitat_class",
          label: "Exploratory U-Net Habitat (10m)",
          provenance_class: "MODEL_DERIVED",
          grid_resolution: "10m",
          has_geotiff: true,
        },
        {
          key: "model_confidence",
          label: "U-Net Top-Class Confidence (10m)",
          provenance_class: "MODEL_DERIVED",
          grid_resolution: "10m",
          has_geotiff: true,
        },
      ],
      model_info: {
        ...COMPLETED_RUN.model_info,
        status: "COMPLETED",
        exploratory_status: "EXPLORATORY_RESEARCH_INFERENCE",
        grid_crs: "EPSG:32643",
        grid_resolution_m: 10,
        valid_predicted_area_ha: 1244.5,
        reason: "Completed exploratory U-Net (resnet34) 7-class habitat inference on 10m EPSG:32643 grid.",
        confidence_summary: {
          mean_pct: 84.2,
          median_pct: 91.5,
          pct_pixels_ge_70: 82.0,
          pct_pixels_ge_90: 54.0,
        },
        class_summary: [
          {
            id: 0,
            key: "water",
            name: "Open water",
            color: "#1f5fbf",
            blue_carbon: false,
            pixel_count: 10000,
            area_ha: 100.0,
            share_of_valid_pct: 8.04,
            confidence_mean_pct: 92.1,
            confidence_median_pct: 96.4,
          },
          {
            id: 1,
            key: "mangrove",
            name: "Mangrove",
            color: "#0b7a3e",
            blue_carbon: true,
            pixel_count: 2500,
            area_ha: 25.0,
            share_of_valid_pct: 2.01,
            confidence_mean_pct: 79.3,
            confidence_median_pct: 82.1,
          },
        ],
        gmw_exploratory_comparison: {
          comparison_type: "EXPLORATORY_SPATIAL_AGREEMENT_ONLY",
          disclaimer: "Exploratory spatial comparison only — neither dataset is locally validated ground truth.",
          gmw_year_compared: 2025,
          both_mangrove_ha: 18.0,
          unet_only_mangrove_ha: 7.0,
          gmw_only_mangrove_ha: 6.39,
          jaccard_iou: 0.573,
          binary_spatial_agreement_pct: 98.9,
        },
        readiness_matrix: [
          {
            position: 0,
            feature: "B2",
            status: "AVAILABLE",
            source: "aws_earth_search",
            asset_identifier: "S2B_43QCU_20251229_0_L2A:blue",
            reference_date: "2025-12-29",
            original_crs: "EPSG:32643",
            original_resolution_m: 10,
            target_grid_crs: "EPSG:32643",
            target_grid_resolution_m: 10,
            transformation: "DN -> refl",
            valid_coverage: 1.0,
            nodata_fraction: 0.0,
            checksum_sha256: "abc",
            compatibility: "COMPATIBLE",
          },
        ],
        limitations: [
          "Training labels derived from GMW v3 intersected with ESA WorldCover across 71 sites.",
        ],
        evaluation: {
          provenance_class: "MODEL_DERIVED",
          evaluation_scope: "Exploratory agreement with GMW reference product (not local accuracy)",
          local_field_validation_status: "LOCAL_FIELD_VALIDATION_UNAVAILABLE",
          checkpoint_sha256: "b486a9f0",
          area_reconciliation: {
            native_10m_grid: {
              crs: "EPSG:32643",
              resolution_m: 10,
              valid_predicted_area_ha: 1217.66,
              mangrove_pixels: 1210,
              mangrove_area_ha: 12.1,
            },
            comparison_30m_grid: {
              crs: "EPSG:32643",
              resolution_m: 30,
              valid_compared_pixels: 13754,
              valid_compared_area_ha: 1237.86,
              unet_mangrove_pixels: 166,
              unet_mangrove_area_ha: 14.94,
              gmw_reference_pixels: 265,
              gmw_reference_area_ha: 23.85,
              gmw_persistent_area_ha: 22.86,
            },
            difference_30m_minus_10m_ha: 2.84,
            explanation: "Mode aggregation across 3x3 blocks shifts mangrove pixel area.",
          },
          binary_confusion_matrix: {
            label: "Exploratory agreement with GMW reference product",
            is_ground_truth_accuracy: false,
            valid_pixel_count: 13754,
            valid_area_ha: 1237.86,
            reconciled: true,
            counts: {
              true_positive_px: 114,
              false_positive_px: 52,
              false_negative_px: 151,
              true_negative_px: 13437,
            },
            areas_ha: {
              true_positive_ha: 10.26,
              false_positive_ha: 4.68,
              false_negative_ha: 13.59,
              true_negative_ha: 1209.33,
            },
            metrics: {
              iou: 0.3596,
              dice_f1: 0.529,
              reference_positive_precision: 0.6867,
              reference_positive_recall: 0.4302,
              specificity: 0.9961,
              balanced_accuracy: 0.7132,
              overall_pixel_agreement: 0.9852,
            },
            class_imbalance: {
              reference_positive_share_pct: 1.93,
              warning: "Non-mangrove dominates; prioritize IoU/F1.",
            },
          },
          confidence_analysis: {
            score_semantics: "Uncalibrated softmax model confidence scores.",
            overall_10m: {
              count: 121766,
              mean_pct: 98.08,
              median_pct: 99.72,
              p10_pct: 96.87,
              p90_pct: 99.98,
              histogram_10pct_bins: {},
            },
            mangrove_threshold_sensitivity_30m: [],
          },
          spatial_disagreement: {
            grid_crs: "EPSG:32643",
            grid_resolution_m: 30,
            categories: {},
            cluster_count: 5,
            clusters: [],
            interpretation_note: "Disagreements are targets for field inspection.",
          },
        },
        sampling_plan: {
          classification: "SAMPLE_TARGET",
          seed: 202604,
          min_distance_m: 90,
          grid_crs: "EPSG:32643",
          grid_resolution_m: 30,
          total_samples: 34,
          generated_at: "2026-12-23T00:00:00Z",
          strata: {},
        },
      },
    };

    mockFetch
      .mockResolvedValueOnce(jsonResponse(SAMPLE_USER))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_PROJECT))
      .mockResolvedValueOnce(jsonResponse(SAMPLE_BOUNDARY))
      .mockResolvedValueOnce(jsonResponse([unetCompletedRun]))
      .mockResolvedValueOnce(jsonResponse(unetCompletedRun))
      .mockResolvedValueOnce(
        jsonResponse({
          project_id: "proj-ansure",
          status: "LOCAL_FIELD_VALIDATION_UNAVAILABLE",
          total_records: 0,
          unreviewed_count: 0,
          reviewed_eligible_count: 0,
          reviewed_excluded_count: 0,
          field_visit_count: 0,
          desk_interpretation_count: 0,
          eligible_for_formal_validation: false,
          note: "No field-reference observations imported.",
        })
      )
      .mockResolvedValueOnce(jsonResponse([]));

    renderEcoWatch();

    await waitFor(() => {
      expect(screen.getByText(/exploratory research inference only:/i)).toBeInTheDocument();
    });

    expect(screen.getByText("84.2%")).toBeInTheDocument();
    expect(screen.getByText(/25\.00 ha/)).toBeInTheDocument();
    expect(screen.getByText(/exploratory agreement vs gmw v4\.1\.12/i)).toBeInTheDocument();
    expect(screen.getByText(/model assessment & field validation/i)).toBeInTheDocument();
    expect(screen.getByText(/LOCAL_FIELD_VALIDATION_UNAVAILABLE/)).toBeInTheDocument();
    expect(screen.getByText(/TP 114/)).toBeInTheDocument();
    expect(screen.getByText("0.3596")).toBeInTheDocument();
    expect(screen.getByText(/34 SAMPLE_TARGET points/i)).toBeInTheDocument();
    expect(screen.getByText(/25-feature model input readiness matrix \(1\/25 available\)/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /exploratory u-net habitat \(10m\)/i }));
    expect(screen.getByText(/exploratory 10 m u-net \(resnet34\) habitat output/i)).toBeInTheDocument();
  });
});
