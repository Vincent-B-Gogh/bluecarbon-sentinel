export type SystemRole = "ADMIN" | "USER";
export type ProjectStatus = "DRAFT" | "ACTIVE" | "ARCHIVED";
export type ProjectRole = "OWNER" | "FIELD_RESEARCHER" | "REVIEWER";
export type Ecosystem = "MANGROVE";

export interface User {
  id: string;
  email: string;
  full_name: string;
  system_role: SystemRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthMessageResponse {
  detail: string;
  user: User | null;
}

export interface Project {
  id: string;
  name: string;
  description: string | null;
  ecosystem: Ecosystem;
  country_code: string;
  state: string | null;
  district: string | null;
  site_name: string | null;
  latitude: number | null;
  longitude: number | null;
  area_ha: number | null;
  status: ProjectStatus;
  created_by: string;
  my_role: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectListResponse {
  items: Project[];
  total: number;
  limit: number;
  offset: number;
}

export interface ProjectCreatePayload {
  name: string;
  description?: string | null;
  ecosystem?: Ecosystem;
  country_code?: string;
  state?: string | null;
  district?: string | null;
  site_name?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  area_ha?: number | null;
  status?: "DRAFT" | "ACTIVE";
}

export interface ProjectUpdatePayload {
  name?: string;
  description?: string | null;
  country_code?: string;
  state?: string | null;
  district?: string | null;
  site_name?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  area_ha?: number | null;
  status?: ProjectStatus;
}

export interface ProjectMember {
  user_id: string;
  email: string;
  full_name: string;
  role: ProjectRole;
  created_at: string;
}

export interface MemberAddPayload {
  email: string;
  role: ProjectRole;
}

export interface HealthResponse {
  status: string;
  database: string;
  app_name: string;
}

export interface BoundaryGeometry {
  type: "Polygon" | "MultiPolygon";
  coordinates: number[][][] | number[][][][];
}

export interface ProjectBoundary {
  id: string;
  project_id: string;
  version: number;
  geometry_type: "Polygon" | "MultiPolygon";
  geometry: BoundaryGeometry;
  crs: string;
  calculated_area_ha: number;
  perimeter_m: number;
  measurement_method: string;
  area_basis: string;
  source: string;
  created_by: string;
  created_at: string;
}

export interface BoundarySummary {
  id: string;
  project_id: string;
  version: number;
  geometry_type: "Polygon" | "MultiPolygon";
  crs: string;
  calculated_area_ha: number;
  perimeter_m: number;
  measurement_method: string;
  source: string;
  created_by: string;
  created_at: string;
  is_current: boolean;
}

export interface BoundaryHistoryResponse {
  project_id: string;
  current_version: number | null;
  ordering: string;
  items: BoundarySummary[];
}

export type ProvenanceClass =
  | "OBSERVED"
  | "DERIVED"
  | "MODEL_DERIVED"
  | "REFERENCE_PRODUCT"
  | "ILLUSTRATIVE";

export interface AssetDescriptor {
  key: string;
  band_role: string;
  resolution_m: number | null;
  scale?: number | null;
  offset?: number | null;
  nodata?: number | null;
}

export interface StacAcquisition {
  provenance_class: ProvenanceClass;
  item_id: string;
  collection: string;
  provider: string;
  platform: string | null;
  acquired_at: string | null;
  cloud_cover_pct: number | null;
  aoi_overlap_pct: number;
  processing_baseline: string | null;
  boa_offset_applied?: boolean | null;
  mgrs_tile: string | null;
  epsg: number | null;
  license: string;
  attribution: string;
  source_reference: string;
  available_bands: string[];
  assets: AssetDescriptor[];
  usable_for_ecowatch: boolean;
  missing_required_bands: string[];
}

export interface StacSearchPayload {
  start_date: string;
  end_date: string;
  max_cloud_cover: number;
  collection?: string;
  limit?: number;
}

export interface StacSearchResponse {
  project_id: string;
  boundary_version: number;
  provider: string;
  collection: string;
  total_found: number;
  items: StacAcquisition[];
}

export interface MonitoringRunCreatePayload {
  t1_item_id: string;
  t2_item_id: string;
  max_cloud_cover: number;
  collection?: string;
}

export interface LayerDescriptor {
  key: string;
  label: string;
  provenance_class: ProvenanceClass;
  grid_resolution?: string;
  has_geotiff: boolean;
}

export interface ReferenceLayerRecord {
  id: string;
  provenance_class: ProvenanceClass;
  dataset_name: string;
  dataset_release: string;
  publisher: string;
  doi: string;
  source_url: string;
  reference_year: number;
  original_resolution_m: number;
  original_crs: string;
  local_analysis_crs: string;
  local_resolution_m: number;
  source_file_identifier: string;
  checksum_sha256: string | null;
  license: string;
  status: string;
  processing_operations: string[];
  warnings: string[];
  spatial_summary: Record<string, unknown>;
  retrieved_at: string;
}

export interface GmwReferenceSummary {
  provenance_class: ProvenanceClass;
  status?: string;
  reason?: string;
  dataset_name: string;
  dataset_release: string;
  doi: string;
  license?: string;
  source_resolution_m?: number;
  comparison_grid_crs?: string;
  comparison_grid_resolution_m?: number;
  year_t1?: number;
  year_t2?: number;
  resampling_method?: string;
  interpretation_label?: string;
  total_valid_comparison_pixels?: number;
  total_valid_comparison_area_ha?: number;
  mapped_extent_2023_ha?: number;
  mapped_extent_2025_ha?: number;
  intersection_persistent_ha?: number;
  product_mapped_gain_ha?: number;
  product_mapped_loss_ha?: number;
  non_mangrove_both_years_ha?: number;
  geodesic_vector_summary?: {
    year_t1_ha: number | null;
    year_t2_ha: number | null;
    net_geodesic_delta_ha: number | null;
  };
  minimum_mapping_unit_note?: string;
}

export interface StratifiedEpochStats {
  valid_pixel_count: number;
  valid_area_ha: number;
  missing_observation_fraction: number;
  ndvi_mean: number | null;
  ndvi_median: number | null;
  ndvi_std: number | null;
  ndmi_mean: number | null;
  ndmi_median: number | null;
  ndmi_std: number | null;
}

export interface StratifiedDeltaStats {
  valid_pixel_count: number;
  valid_area_ha: number;
  missing_observation_fraction: number;
  ndvi_mean_delta: number | null;
  ndvi_median_delta: number | null;
  ndvi_std_delta: number | null;
  ndmi_mean_delta: number | null;
  ndmi_median_delta: number | null;
  ndmi_std_delta: number | null;
}

export interface StratifiedStratumSummary {
  stratum_total_pixels: number;
  stratum_area_ha: number;
  interpretation_note: string;
  t1: StratifiedEpochStats;
  t2: StratifiedEpochStats;
  temporal_delta: StratifiedDeltaStats;
}

export interface MangroveStratifiedSummary {
  provenance_class: ProvenanceClass;
  comparison_grid_crs: string;
  comparison_grid_resolution_m: number;
  resampling_details: Record<string, string>;
  strata: Record<string, StratifiedStratumSummary>;
}

export interface IndexSummaryStats {
  valid_pixel_count: number;
  masked_pixel_count: number;
  aoi_total_pixels: number;
  aoi_valid_fraction: number;
  valid_area_ha: number;
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  p10: number | null;
  p90: number | null;
  std: number | null;
  by_scl_class?: Record<
    string,
    { pixel_count: number; area_ha: number; mean: number; median: number; p25: number; p75: number }
  >;
  analytical_distribution?: {
    lt_0?: number;
    lt_neg0_2?: number;
    neg0_2_to_0?: number;
    "0_to_0_3": number;
    "0_3_to_0_6": number;
    gte_0_6: number;
    note: string;
  };
}

export interface EpochSummary {
  provenance_class: ProvenanceClass;
  aoi_valid_fraction: number;
  aoi_total_pixels: number;
  valid_pixel_count: number;
  masked_pixel_count: number;
  scl_class_counts: Record<string, number>;
  scl_qc?: {
    accepted_classes: number[];
    coverage_label: string;
    accepted_scl_fraction: number;
    effective_valid_fraction: number;
    vegetation_fraction: number;
    non_vegetated_fraction: number;
    water_fraction: number;
    cloud_and_cirrus_fraction: number;
    cloud_shadow_fraction: number;
    invalid_unclassified_fraction: number;
    nodata_fraction: number;
  };
  ndvi: IndexSummaryStats;
  ndmi: IndexSummaryStats;
}

export interface DeltaSummary {
  compared_valid_pixels: number;
  compared_area_ha: number;
  compared_aoi_fraction: number;
  mean_delta: number | null;
  median_delta: number | null;
  p10_delta: number | null;
  p90_delta: number | null;
  positive_change_area_ha: number;
  negative_change_area_ha: number;
  stable_area_ha: number;
}

export interface ChangeSummary {
  provenance_class: ProvenanceClass;
  classification_note: string;
  change_threshold_convention: number;
  threshold_convention_note: string;
  compared_valid_pixels: number;
  compared_area_ha: number;
  compared_aoi_fraction: number;
  ndvi_change: DeltaSummary;
  ndmi_change: DeltaSummary;
}

export interface FeatureReadinessEntry {
  position: number;
  feature: string;
  status: "AVAILABLE" | "PARTIAL" | "UNAVAILABLE" | "INVALID" | string;
  source: string;
  asset_identifier: string;
  reference_date: string | null;
  original_crs: string | null;
  original_resolution_m: number;
  target_grid_crs: string;
  target_grid_resolution_m: number;
  transformation: string;
  valid_coverage: number;
  nodata_fraction: number;
  checksum_sha256: string | null;
  compatibility: string;
}

export interface ModelClassSummary {
  id: number;
  key: string;
  name: string;
  color: string;
  blue_carbon: boolean;
  pixel_count: number;
  area_ha: number;
  share_of_valid_pct: number;
  confidence_mean_pct: number | null;
  confidence_median_pct: number | null;
}

export interface ModelConfidenceSummary {
  mean_pct?: number;
  median_pct?: number;
  p10_pct?: number;
  p90_pct?: number;
  pct_pixels_ge_70?: number;
  pct_pixels_ge_90?: number;
}

export interface GmwExploratoryComparison {
  comparison_type: string;
  disclaimer: string;
  comparison_grid_crs?: string;
  comparison_grid_resolution_m?: number;
  gmw_year_compared?: number;
  valid_compared_area_ha?: number;
  both_mangrove_ha?: number;
  unet_only_mangrove_ha?: number;
  gmw_only_mangrove_ha?: number;
  neither_mangrove_ha?: number;
  jaccard_iou?: number;
  binary_spatial_agreement_pct?: number;
  gmw_persistent_mangrove_total_ha?: number;
  unet_classes_within_gmw_persistent?: Array<{
    class_id: number;
    key: string;
    name: string;
    pixels_30m: number;
    area_ha: number;
    share_of_persistent_pct: number;
  }>;
}

export interface ModelFeasibilityInfo {
  provenance_class: ProvenanceClass;
  status: string;
  exploratory_status?: string;
  model_name?: string;
  arch?: string;
  encoder?: string;
  checkpoint_filename?: string;
  checkpoint_sha256: string | null;
  target_item_id?: string;
  target_acquired_at?: string | null;
  grid_crs?: string;
  grid_resolution_m?: number;
  valid_predicted_pixels_10m?: number;
  valid_predicted_area_ha?: number;
  required_feature_count?: number;
  required_features?: string[];
  missing_features?: string[];
  missing_input_groups?: Record<string, string>;
  readiness_matrix?: FeatureReadinessEntry[];
  class_summary?: ModelClassSummary[];
  confidence_summary?: ModelConfidenceSummary;
  priors_applied?: {
    center_lat_deg: number;
    mangrove_lat_range: [number, number];
    mangrove_possible_at_site: boolean;
    pixels_reassigned_by_lat_prior: number;
  };
  sources?: Record<string, unknown>;
  gmw_exploratory_comparison?: GmwExploratoryComparison | null;
  evaluation?: ModelEvaluationSummary | null;
  sampling_plan?: SamplingPlanSummary | null;
  limitations?: string[];
  reason: string;
}

export interface ModelEvaluationSummary {
  provenance_class: ProvenanceClass;
  evaluation_scope: string;
  local_field_validation_status: string;
  checkpoint_sha256: string | null;
  area_reconciliation: {
    native_10m_grid: {
      crs: string;
      resolution_m: number;
      valid_predicted_area_ha: number;
      mangrove_pixels: number;
      mangrove_area_ha: number;
    };
    comparison_30m_grid: {
      crs: string;
      resolution_m: number;
      valid_compared_pixels: number;
      valid_compared_area_ha: number;
      unet_mangrove_pixels: number;
      unet_mangrove_area_ha: number;
      gmw_reference_pixels: number;
      gmw_reference_area_ha: number;
      gmw_persistent_area_ha: number;
    };
    difference_30m_minus_10m_ha: number;
    explanation: string;
  };
  binary_confusion_matrix: {
    label: string;
    is_ground_truth_accuracy: boolean;
    valid_pixel_count: number;
    valid_area_ha: number;
    reconciled: boolean;
    counts: {
      true_positive_px: number;
      false_positive_px: number;
      false_negative_px: number;
      true_negative_px: number;
    };
    areas_ha: {
      true_positive_ha: number;
      false_positive_ha: number;
      false_negative_ha: number;
      true_negative_ha: number;
    };
    metrics: {
      iou: number | null;
      dice_f1: number | null;
      reference_positive_precision: number | null;
      reference_positive_recall: number | null;
      specificity: number | null;
      balanced_accuracy: number | null;
      overall_pixel_agreement: number | null;
    };
    class_imbalance: {
      reference_positive_share_pct: number;
      warning: string;
    };
  };
  confidence_analysis: {
    score_semantics: string;
    overall_10m: {
      count: number;
      mean_pct: number | null;
      median_pct: number | null;
      p10_pct: number | null;
      p90_pct: number | null;
      histogram_10pct_bins: Record<string, number>;
    };
    mangrove_threshold_sensitivity_30m: Array<{
      confidence_threshold_pct: number;
      retained_unet_mangrove_px: number;
      abstained_unet_mangrove_px: number;
      iou: number | null;
      dice_f1: number | null;
      precision: number | null;
      recall: number | null;
    }>;
  };
  spatial_disagreement: {
    grid_crs: string;
    grid_resolution_m: number;
    categories: Record<string, { code: number; pixel_count: number; area_ha: number }>;
    cluster_count: number;
    clusters: Array<{
      category: string;
      pixel_count: number;
      area_ha: number;
      centroid_lat: number;
      centroid_lon: number;
      mean_confidence_score_pct: number | null;
      reference_context: string;
    }>;
    interpretation_note: string;
  };
}

export interface SamplingPlanSummary {
  classification: string;
  seed: number;
  min_distance_m: number;
  grid_crs: string;
  grid_resolution_m: number;
  total_samples: number;
  generated_at: string;
  strata: Record<
    string,
    {
      label: string;
      eligible_pixels: number;
      requested_count: number;
      generated_count: number;
      priority: string;
    }
  >;
}

export interface SampleTargetProperties {
  sample_id: string;
  classification: string;
  project_id: string;
  monitoring_run_id: string;
  boundary_version: number;
  longitude: number;
  latitude: number;
  sampling_stratum: string;
  unet_predicted_class: string;
  model_confidence_score_pct: number | null;
  gmw_reference_class: string;
  source_resolution_m: number;
  priority: string;
  rationale: string;
  generated_at: string;
  seed: number;
  min_distance_m: number;
}

export interface SampleTargetFeature {
  type: "Feature";
  geometry: {
    type: "Point";
    coordinates: [number, number];
  };
  properties: SampleTargetProperties;
}

export interface SamplePlanGeoJSON {
  type: "FeatureCollection";
  metadata: {
    classification: string;
    notice: string;
    project_id: string;
    monitoring_run_id: string;
    boundary_version: number;
    seed: number;
    min_distance_m: number;
    total_samples: number;
    generated_at: string;
  };
  features: SampleTargetFeature[];
}

export interface FieldReferenceRecord {
  id: string;
  project_id: string;
  observation_id: string;
  observation_date: string;
  latitude: number;
  longitude: number;
  observed_habitat_class: string;
  observation_method: string;
  observer_or_source: string;
  positional_accuracy_m: number | null;
  notes: string | null;
  evidence_identifier: string | null;
  sample_id?: string | null;
  monitoring_run_id?: string | null;
  provenance_class: string;
  review_status: string;
  review_notes?: string | null;
  source_format: string;
  source_filename: string | null;
  imported_by?: string;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  created_at: string;
}

export interface FieldReferenceCreatePayload {
  observation_id: string;
  observation_date: string;
  latitude: number;
  longitude: number;
  observed_habitat_class: string;
  observation_method: string;
  observer_or_source: string;
  positional_accuracy_m?: number | null;
  notes?: string | null;
  evidence_identifier?: string | null;
  sample_id?: string | null;
  monitoring_run_id?: string | null;
}

export interface FieldReferenceEvaluationResult {
  project_id: string;
  monitoring_run_id: string;
  status: string;
  raster_crs: string | null;
  raster_resolution_m: number | null;
  max_temporal_mismatch_days: number;
  max_sample_distance_m: number;
  total_observations: number;
  eligible_field_visit_count: number;
  eligible_desk_interpretation_count: number;
  excluded_count: number;
  exclusion_reasons: Record<string, number>;
  class_sample_counts: Record<string, number>;
  field_visit_confusion_matrix: {
    n_samples: number;
    true_positive: number;
    false_positive: number;
    false_negative: number;
    true_negative: number;
    iou: number | null;
    dice_f1: number | null;
    precision: number | null;
    recall: number | null;
    overall_agreement: number | null;
    sufficient_for_formal_accuracy: boolean;
  } | null;
  desk_interpretation_confusion_matrix: {
    n_samples: number;
    true_positive: number;
    false_positive: number;
    false_negative: number;
    true_negative: number;
    iou: number | null;
    dice_f1: number | null;
    precision: number | null;
    recall: number | null;
    overall_agreement: number | null;
    sufficient_for_formal_accuracy: boolean;
  } | null;
  sampled_records: Array<{
    observation_id: string;
    observation_method: string;
    review_status: string;
    observed_habitat_class: string;
    predicted_habitat_class: string | null;
    positional_accuracy_m: number | null;
    temporal_mismatch_days: number | null;
    distance_to_sample_m: number | null;
    eligible: boolean;
    exclusion_reason: string | null;
  }>;
  warnings: string[];
  note: string;
}

export interface FieldReferenceImportSummary {
  project_id: string;
  source_format: string;
  source_sha256: string;
  imported_count: number;
  rejected_count: number;
  rejected_reasons: string[];
  observations: FieldReferenceRecord[];
  validation_notice: string;
}

export interface FieldValidationEligibilitySummary {
  project_id: string;
  status: string;
  total_records: number;
  unreviewed_count: number;
  reviewed_eligible_count: number;
  reviewed_excluded_count: number;
  field_visit_count: number;
  desk_interpretation_count: number;
  eligible_for_formal_validation: boolean;
  note: string;
}

export interface MonitoringResults {
  analysis_crs: string;
  output_resolution_m: number;
  grid_dimensions: { width: number; height: number };
  overlay_coordinates: [number, number][];
  reference_overlay_coordinates?: [number, number][];
  model_overlay_coordinates?: [number, number][];
  t1: EpochSummary;
  t2: EpochSummary;
  change: ChangeSummary;
  gmw_reference?: GmwReferenceSummary;
  mangrove_stratified?: MangroveStratifiedSummary;
}

export interface MonitoringRunSummary {
  id: string;
  project_id: string;
  boundary_version: number;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "FAILED";
  provider: string;
  stac_collection: string;
  t1_item_id: string;
  t2_item_id: string;
  t1_acquired_at: string | null;
  t2_acquired_at: string | null;
  analysis_crs: string | null;
  output_resolution_m: number;
  model_status: string;
  manifest_sha256: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface MonitoringRunDetail extends MonitoringRunSummary {
  boundary_id: string;
  created_by: string;
  max_cloud_cover: number;
  cloud_mask_method: string;
  t1_metadata: StacAcquisition | null;
  t2_metadata: StacAcquisition | null;
  results: MonitoringResults | null;
  model_info: ModelFeasibilityInfo | null;
  warnings: string[];
  software_versions: Record<string, string>;
  available_layers: LayerDescriptor[];
  reference_layers?: ReferenceLayerRecord[];
  report_available: boolean;
  manifest_available: boolean;
  error_message: string | null;
  started_at: string | null;
}

export interface ArtifactCheckResult {
  identifier: string;
  expected_sha256: string;
  actual_sha256: string | null;
  expected_size_bytes: number;
  actual_size_bytes: number | null;
  status: "VALID" | "MISSING" | "HASH_MISMATCH";
}

export interface ManifestVerificationResponse {
  run_id: string;
  verified: boolean;
  manifest_sha256_expected: string | null;
  manifest_sha256_actual: string | null;
  manifest_intact: boolean;
  checked_at: string;
  total_artifacts: number;
  valid_artifacts: number;
  missing_artifacts: string[];
  mismatched_artifacts: string[];
  artifacts: ArtifactCheckResult[];
}
