import type {
  AuthMessageResponse,
  BoundaryHistoryResponse,
  FieldReferenceCreatePayload,
  FieldReferenceEvaluationResult,
  FieldReferenceImportSummary,
  FieldReferenceRecord,
  FieldValidationEligibilitySummary,
  HealthResponse,
  ManifestVerificationResponse,
  MemberAddPayload,
  MonitoringRunCreatePayload,
  MonitoringRunDetail,
  MonitoringRunSummary,
  Project,
  ProjectBoundary,
  ProjectCreatePayload,
  ProjectListResponse,
  ProjectMember,
  ProjectStatus,
  ProjectUpdatePayload,
  SamplePlanGeoJSON,
  StacAcquisition,
  StacSearchPayload,
  StacSearchResponse,
  User,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function extractErrorMessage(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data?.detail === "string") {
      return data.detail;
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      return data.detail
        .map((item: { msg?: string }) => item.msg || "Validation error")
        .join("; ");
    }
  } catch {
    // Non-JSON response fallback
  }
  return response.statusText || `Request failed (${response.status})`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    throw new ApiError(response.status, await extractErrorMessage(response));
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const api = {
  health(): Promise<HealthResponse> {
    return request<HealthResponse>("/health");
  },

  register(payload: { email: string; full_name: string; password: string }): Promise<User> {
    return request<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  login(payload: { email: string; password: string }): Promise<AuthMessageResponse> {
    return request<AuthMessageResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  logout(): Promise<AuthMessageResponse> {
    return request<AuthMessageResponse>("/auth/logout", {
      method: "POST",
    });
  },

  me(): Promise<User> {
    return request<User>("/auth/me");
  },

  listProjects(params?: {
    status?: ProjectStatus;
    limit?: number;
    offset?: number;
  }): Promise<ProjectListResponse> {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.limit !== undefined) query.set("limit", String(params.limit));
    if (params?.offset !== undefined) query.set("offset", String(params.offset));
    const qs = query.toString();
    return request<ProjectListResponse>(`/projects${qs ? `?${qs}` : ""}`);
  },

  createProject(payload: ProjectCreatePayload): Promise<Project> {
    return request<Project>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getProject(projectId: string): Promise<Project> {
    return request<Project>(`/projects/${encodeURIComponent(projectId)}`);
  },

  updateProject(projectId: string, payload: ProjectUpdatePayload): Promise<Project> {
    return request<Project>(`/projects/${encodeURIComponent(projectId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listMembers(projectId: string): Promise<ProjectMember[]> {
    return request<ProjectMember[]>(`/projects/${encodeURIComponent(projectId)}/members`);
  },

  addMember(projectId: string, payload: MemberAddPayload): Promise<ProjectMember> {
    return request<ProjectMember>(`/projects/${encodeURIComponent(projectId)}/members`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  removeMember(projectId: string, userId: string): Promise<void> {
    return request<void>(
      `/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}`,
      { method: "DELETE" }
    );
  },

  uploadBoundary(projectId: string, file: File): Promise<ProjectBoundary> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("source", "geojson_upload");
    return request<ProjectBoundary>(`/projects/${encodeURIComponent(projectId)}/boundary`, {
      method: "POST",
      body: formData,
    });
  },

  getCurrentBoundary(projectId: string): Promise<ProjectBoundary> {
    return request<ProjectBoundary>(`/projects/${encodeURIComponent(projectId)}/boundary`);
  },

  getBoundaryHistory(projectId: string): Promise<BoundaryHistoryResponse> {
    return request<BoundaryHistoryResponse>(
      `/projects/${encodeURIComponent(projectId)}/boundary/history`
    );
  },

  getBoundaryVersion(projectId: string, version: number): Promise<ProjectBoundary> {
    return request<ProjectBoundary>(
      `/projects/${encodeURIComponent(projectId)}/boundary/history/${version}`
    );
  },

  getBoundaryDownloadUrl(projectId: string, version?: number): string {
    const base = `${API_BASE}/projects/${encodeURIComponent(projectId)}/boundary.geojson`;
    return version !== undefined ? `${base}?version=${version}` : base;
  },

  searchAcquisitions(
    projectId: string,
    payload: StacSearchPayload
  ): Promise<StacSearchResponse> {
    return request<StacSearchResponse>(
      `/projects/${encodeURIComponent(projectId)}/ecowatch/acquisitions/search`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  getAcquisition(
    projectId: string,
    itemId: string,
    collection = "sentinel-2-l2a"
  ): Promise<StacAcquisition> {
    return request<StacAcquisition>(
      `/projects/${encodeURIComponent(projectId)}/ecowatch/acquisitions/${encodeURIComponent(itemId)}?collection=${encodeURIComponent(collection)}`
    );
  },

  startMonitoringRun(
    projectId: string,
    payload: MonitoringRunCreatePayload
  ): Promise<MonitoringRunDetail> {
    return request<MonitoringRunDetail>(
      `/projects/${encodeURIComponent(projectId)}/ecowatch/runs`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  listMonitoringRuns(projectId: string): Promise<MonitoringRunSummary[]> {
    return request<MonitoringRunSummary[]>(
      `/projects/${encodeURIComponent(projectId)}/ecowatch/runs`
    );
  },

  getMonitoringRun(projectId: string, runId: string): Promise<MonitoringRunDetail> {
    return request<MonitoringRunDetail>(
      `/projects/${encodeURIComponent(projectId)}/ecowatch/runs/${encodeURIComponent(runId)}`
    );
  },

  verifyMonitoringRun(
    projectId: string,
    runId: string
  ): Promise<ManifestVerificationResponse> {
    return request<ManifestVerificationResponse>(
      `/projects/${encodeURIComponent(projectId)}/ecowatch/runs/${encodeURIComponent(runId)}/verify`,
      { method: "POST" }
    );
  },

  getLayerUrl(
    projectId: string,
    runId: string,
    layerName: string,
    format: "png" | "tif" = "png"
  ): string {
    return `${API_BASE}/projects/${encodeURIComponent(projectId)}/ecowatch/runs/${encodeURIComponent(runId)}/layers/${encodeURIComponent(layerName)}?format=${format}`;
  },

  getReportUrl(projectId: string, runId: string): string {
    return `${API_BASE}/projects/${encodeURIComponent(projectId)}/ecowatch/runs/${encodeURIComponent(runId)}/report.pdf`;
  },

  getManifestUrl(projectId: string, runId: string): string {
    return `${API_BASE}/projects/${encodeURIComponent(projectId)}/ecowatch/runs/${encodeURIComponent(runId)}/manifest`;
  },

  getSamplePlanUrl(projectId: string, runId: string, format: "geojson" | "csv"): string {
    return `${API_BASE}/projects/${encodeURIComponent(projectId)}/ecowatch/runs/${encodeURIComponent(runId)}/sample-plan?format=${format}`;
  },

  getSamplePlanGeoJSON(projectId: string, runId: string): Promise<SamplePlanGeoJSON> {
    return request<SamplePlanGeoJSON>(
      `/projects/${encodeURIComponent(projectId)}/ecowatch/runs/${encodeURIComponent(runId)}/sample-plan?format=geojson`
    );
  },

  createFieldReference(
    projectId: string,
    payload: FieldReferenceCreatePayload
  ): Promise<FieldReferenceRecord> {
    return request<FieldReferenceRecord>(
      `/projects/${encodeURIComponent(projectId)}/field-references`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  listFieldReferences(
    projectId: string,
    filters?: { review_status?: string; observation_method?: string }
  ): Promise<FieldReferenceRecord[]> {
    const qs = new URLSearchParams();
    if (filters?.review_status) qs.set("review_status", filters.review_status);
    if (filters?.observation_method) qs.set("observation_method", filters.observation_method);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<FieldReferenceRecord[]>(
      `/projects/${encodeURIComponent(projectId)}/field-references${suffix}`
    );
  },

  reviewFieldReference(
    projectId: string,
    referenceId: string,
    payload: { review_status: "ACCEPTED" | "REJECTED"; review_notes?: string | null }
  ): Promise<FieldReferenceRecord> {
    return request<FieldReferenceRecord>(
      `/projects/${encodeURIComponent(projectId)}/field-references/${encodeURIComponent(referenceId)}/review`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      }
    );
  },

  evaluateFieldReferences(
    projectId: string,
    runId: string
  ): Promise<FieldReferenceEvaluationResult> {
    return request<FieldReferenceEvaluationResult>(
      `/projects/${encodeURIComponent(projectId)}/field-references/evaluate?run_id=${encodeURIComponent(runId)}`,
      { method: "POST" }
    );
  },

  getFieldValidationEligibility(projectId: string): Promise<FieldValidationEligibilitySummary> {
    return request<FieldValidationEligibilitySummary>(
      `/projects/${encodeURIComponent(projectId)}/field-references/eligibility`
    );
  },

  importFieldReferences(
    projectId: string,
    file: File,
    sourceFormat: "csv" | "geojson"
  ): Promise<FieldReferenceImportSummary> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("source_format", sourceFormat);
    return request<FieldReferenceImportSummary>(
      `/projects/${encodeURIComponent(projectId)}/field-references/import`,
      { method: "POST", body: formData }
    );
  },
};
