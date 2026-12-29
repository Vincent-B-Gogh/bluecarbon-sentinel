import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Cpu,
  Download,
  FileText,
  Layers,
  Satellite,
  ShieldCheck,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { ProjectMap } from "../../components/ProjectMap";
import { ModelAssessmentSection } from "./ModelAssessmentSection";
import {
  Alert,
  Button,
  Card,
  Input,
  LoadingState,
  PageHeader,
  ProvenanceBadge,
  RoleBadge,
  StatusBadge,
} from "../../components/ui/Primitives";
import { ApiError, api } from "../../services/api";
import type {
  ManifestVerificationResponse,
  MonitoringRunDetail,
  MonitoringRunSummary,
  Project,
  ProjectBoundary,
  StacAcquisition,
  StacSearchResponse,
} from "../../types/api";

function formatNumber(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toFixed(digits);
}

function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return iso.slice(0, 10);
}

function LayerLegend({ layerKey }: { layerKey: string }) {
  if (layerKey === "model_habitat_class") {
    return (
      <div className="space-y-1.5 text-xs text-slate-300">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#1f5fbf]" /> Water
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#0b7a3e]" /> Mangrove
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#9bb52a]" /> Salt marsh
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#14a3a0]" /> Seagrass
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#c07a2c]" /> Tidal flat
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#8b9199]" /> Other land
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#a0529b]" /> Freshwater
          </span>
        </div>
        <div className="text-slate-400">
          Exploratory 10 m U-Net (resnet34) habitat output [MODEL_DERIVED] · Trained on GMW v3 ∩
          WorldCover (not local ground truth)
        </div>
      </div>
    );
  }
  if (layerKey === "model_disagreement") {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-emerald-500" /> Agreement (Mangrove)
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-sky-500" /> U-Net Only
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-rose-500" /> GMW Only
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-slate-500/60" /> Agreement (Non-Mangrove)
          </span>
        </div>
        <span className="text-slate-400">30 m comparison grid · Disagreement ≠ error</span>
      </div>
    );
  }
  if (layerKey === "model_confidence") {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
        <div className="flex items-center gap-3">
          <span>Top-class softmax confidence:</span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#d97706]" /> Low (~30%)
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#0e7490]" /> Moderate (~65%)
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-3 w-3 rounded-sm bg-[#059669]" /> High (≥90%)
          </span>
        </div>
        <span className="text-slate-400">10 m U-Net prediction probability (%)</span>
      </div>
    );
  }
  if (layerKey.startsWith("reference_gmw_")) {
    const colorNote =
      layerKey === "reference_gmw_gain"
        ? { swatch: "bg-sky-400", text: "GMW-mapped 2025 only (product-mapped gain)" }
        : layerKey === "reference_gmw_loss"
          ? { swatch: "bg-rose-500", text: "GMW-mapped 2023 only (product-mapped loss)" }
          : layerKey === "reference_gmw_persistent"
            ? { swatch: "bg-emerald-600", text: "Persistent GMW mangrove (2023 ∩ 2025)" }
            : {
                swatch: layerKey === "reference_gmw_2023" ? "bg-emerald-500" : "bg-teal-500",
                text: `GMW v4.1.12 mapped mangrove extent (${layerKey.endsWith("2023") ? "2023" : "2025"})`,
              };
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
        <span className="inline-flex items-center gap-1.5">
          <span className={`h-3 w-3 rounded-sm ${colorNote.swatch}`} /> {colorNote.text}
        </span>
        <span className="text-slate-400">
          Source ~30 m (GMW v4.1.12, DOI 10.5281/zenodo.21346457, CC-BY-4.0) · Not ground truth
        </span>
      </div>
    );
  }
  if (layerKey.startsWith("mangrove_")) {
    const isNdvi = layerKey.endsWith("_ndvi");
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
        <span>
          Sentinel-2 {isNdvi ? "NDVI" : "NDMI"} strictly within GMW mapped mangrove pixels (30 m
          comparison grid; outside mask transparent).
        </span>
        <span className="text-slate-400">Masked by GMW v4.1.12 + SCL &#123;4, 5, 6&#125;</span>
      </div>
    );
  }
  if (layerKey.endsWith("_truecolor")) {
    return (
      <div className="text-xs text-slate-300">
        Scaled Sentinel-2 L2A RGB composite (B04/B03/B02) clipped to AOI at 20 m common grid.
      </div>
    );
  }
  if (layerKey.endsWith("_valid_mask")) {
    return (
      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-300">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-sm bg-emerald-500" /> SCL-valid pixel (classes 4
          vegetation, 5 non-vegetated, 6 water)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-sm bg-rose-500" /> Excluded (shadow, cloud, cirrus,
          unclassified, defective, nodata)
        </span>
      </div>
    );
  }
  if (layerKey.startsWith("change_")) {
    return (
      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-300">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-sm bg-rose-500" /> Negative Δ (&lt; -0.05)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-sm bg-slate-400" /> Within ±0.05
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-sm bg-emerald-500" /> Positive Δ (&gt; +0.05)
        </span>
      </div>
    );
  }
  if (layerKey.endsWith("_ndvi")) {
    return (
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
        <span>NDVI scale:</span>
        <span className="inline-flex items-center gap-1">
          <span className="h-3 w-3 rounded-sm bg-[#1f5fbf]" /> Water / low
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="h-3 w-3 rounded-sm bg-[#b0986c]" /> Mudflat / bare
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="h-3 w-3 rounded-sm bg-[#91be52]" /> Moderate canopy
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="h-3 w-3 rounded-sm bg-[#074f2c]" /> Dense vegetation
        </span>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
      <span>NDMI scale:</span>
      <span className="inline-flex items-center gap-1">
        <span className="h-3 w-3 rounded-sm bg-[#c98b57]" /> Low canopy moisture
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="h-3 w-3 rounded-sm bg-[#d5ddaa]" /> Transitional
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="h-3 w-3 rounded-sm bg-[#0f766e]" /> High canopy / surface moisture
      </span>
    </div>
  );
}

export function EcoWatchPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get("tab") || "all";
  const activeTab = (
    ["all", "observations", "indices", "reference", "model", "fieldtrace", "evidence"].includes(
      rawTab
    )
      ? rawTab
      : "all"
  ) as "all" | "observations" | "indices" | "reference" | "model" | "fieldtrace" | "evidence";

  const showSection = (name: "observations" | "indices" | "reference" | "model" | "fieldtrace" | "evidence") =>
    activeTab === "all" || activeTab === name;

  const setTab = (tab: string) => {
    const next = new URLSearchParams(searchParams);
    if (tab === "all") next.delete("tab");
    else next.set("tab", tab);
    setSearchParams(next, { replace: true });
  };

  const [project, setProject] = useState<Project | null>(null);
  const [boundary, setBoundary] = useState<ProjectBoundary | null>(null);
  const [boundaryMissing, setBoundaryMissing] = useState(false);

  const [startDate, setStartDate] = useState("2023-12-01");
  const [endDate, setEndDate] = useState("2025-12-31");
  const [maxCloudCover, setMaxCloudCover] = useState("15");
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<StacSearchResponse | null>(null);

  const [t1ItemId, setT1ItemId] = useState<string>("");
  const [t2ItemId, setT2ItemId] = useState<string>("");

  const [runs, setRuns] = useState<MonitoringRunSummary[]>([]);
  const [selectedRun, setSelectedRun] = useState<MonitoringRunDetail | null>(null);
  const [runningAnalysis, setRunningAnalysis] = useState(false);

  const [activeLayerKey, setActiveLayerKey] = useState<string>("change_ndvi");
  const [rasterOpacity, setRasterOpacity] = useState<number>(0.85);

  const [verifying, setVerifying] = useState(false);
  const [verification, setVerification] = useState<ManifestVerificationResponse | null>(null);

  const [sampleTargets, setSampleTargets] = useState<import("../../types/api").SampleTargetFeature[]>([]);
  const [fieldObservations, setFieldObservations] = useState<import("../../types/api").FieldReferenceRecord[]>([]);
  const [showSampleTargets, setShowSampleTargets] = useState(true);
  const [showFieldObservations, setShowFieldObservations] = useState(true);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const canRunMonitoring =
    user?.system_role === "ADMIN" ||
    project?.my_role === "OWNER" ||
    project?.my_role === "FIELD_RESEARCHER" ||
    project?.my_role === "ADMIN";

  const refreshFieldPins = useCallback(async (pid: string, runDetail: MonitoringRunDetail | null) => {
    try {
      const obs = await api.listFieldReferences(pid);
      setFieldObservations(obs);
    } catch {
      setFieldObservations([]);
    }
    if (runDetail?.model_info?.sampling_plan) {
      try {
        const sp = await api.getSamplePlanGeoJSON(pid, runDetail.id);
        setSampleTargets(sp.features || []);
      } catch {
        setSampleTargets([]);
      }
    } else {
      setSampleTargets([]);
    }
  }, []);

  const loadRunDetail = useCallback(
    async (pid: string, runId: string) => {
      const detail = await api.getMonitoringRun(pid, runId);
      setSelectedRun(detail);
      setVerification(null);
      if (detail.available_layers.length > 0) {
        const preferred =
          detail.available_layers.find((l) => l.key === "change_ndvi") ??
          detail.available_layers[0];
        setActiveLayerKey(preferred.key);
      }
      void refreshFieldPins(pid, detail);
    },
    [refreshFieldPins]
  );

  const loadInitial = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    setBoundaryMissing(false);
    try {
      const proj = await api.getProject(projectId);
      setProject(proj);

      try {
        const bnd = await api.getCurrentBoundary(projectId);
        setBoundary(bnd);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setBoundary(null);
          setBoundaryMissing(true);
        } else {
          throw err;
        }
      }

      const runList = await api.listMonitoringRuns(projectId);
      setRuns(runList);
      if (runList.length > 0) {
        await loadRunDetail(projectId, runList[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load EcoWatch workspace.");
    } finally {
      setLoading(false);
    }
  }, [projectId, loadRunDetail]);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  async function handleSearchAcquisitions(e: React.FormEvent) {
    e.preventDefault();
    if (!projectId) return;
    setError(null);
    setSearching(true);
    try {
      const cloudNum = Number(maxCloudCover);
      if (Number.isNaN(cloudNum) || cloudNum < 0 || cloudNum > 100) {
        throw new Error("Max cloud cover must be between 0 and 100%.");
      }
      const res = await api.searchAcquisitions(projectId, {
        start_date: startDate,
        end_date: endDate,
        max_cloud_cover: cloudNum,
        collection: "sentinel-2-l2a",
        limit: 20,
      });
      setSearchResult(res);

      const usable = res.items.filter((item) => item.usable_for_ecowatch);
      if (usable.length >= 2 && !t1ItemId && !t2ItemId) {
        const sorted = [...usable].sort((a, b) =>
          (a.acquired_at || "").localeCompare(b.acquired_at || "")
        );
        setT1ItemId(sorted[0].item_id);
        setT2ItemId(sorted[sorted.length - 1].item_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to search STAC acquisitions.");
    } finally {
      setSearching(false);
    }
  }

  async function handleStartRun() {
    if (!projectId || !t1ItemId || !t2ItemId) return;
    setError(null);
    setRunningAnalysis(true);
    setVerification(null);
    try {
      const created = await api.startMonitoringRun(projectId, {
        t1_item_id: t1ItemId,
        t2_item_id: t2ItemId,
        max_cloud_cover: Number(maxCloudCover) || 20,
        collection: "sentinel-2-l2a",
      });
      setSelectedRun(created);
      if (created.available_layers.length > 0) {
        const preferred =
          created.available_layers.find((l) => l.key === "change_ndvi") ??
          created.available_layers[0];
        setActiveLayerKey(preferred.key);
      }
      const updatedList = await api.listMonitoringRuns(projectId);
      setRuns(updatedList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Monitoring run failed.");
    } finally {
      setRunningAnalysis(false);
    }
  }

  async function handleVerifyIntegrity() {
    if (!projectId || !selectedRun) return;
    setVerifying(true);
    setError(null);
    try {
      const result = await api.verifyMonitoringRun(projectId, selectedRun.id);
      setVerification(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Manifest verification failed.");
    } finally {
      setVerifying(false);
    }
  }

  const activeLayerMeta = useMemo(
    () => selectedRun?.available_layers.find((l) => l.key === activeLayerKey) ?? null,
    [selectedRun, activeLayerKey]
  );

  const rasterOverlay = useMemo(() => {
    if (
      !projectId ||
      !selectedRun ||
      selectedRun.status !== "COMPLETED" ||
      !selectedRun.results?.overlay_coordinates ||
      !activeLayerMeta
    ) {
      return null;
    }
    const coords =
      activeLayerMeta.grid_resolution === "10m" &&
      selectedRun.results.model_overlay_coordinates
        ? selectedRun.results.model_overlay_coordinates
        : activeLayerMeta.grid_resolution === "30m" &&
            selectedRun.results.reference_overlay_coordinates
          ? selectedRun.results.reference_overlay_coordinates
          : selectedRun.results.overlay_coordinates;
    return {
      url: api.getLayerUrl(projectId, selectedRun.id, activeLayerMeta.key, "png"),
      coordinates: coords,
    };
  }, [projectId, selectedRun, activeLayerMeta]);

  if (loading) {
    return <LoadingState label="Loading EcoWatch monitoring workspace..." />;
  }

  if (!project) {
    return (
      <div className="space-y-4">
        <Link to="/projects" className="inline-flex items-center gap-1.5 text-sm text-teal-400">
          <ArrowLeft className="h-4 w-4" /> Back to projects
        </Link>
        <Alert variant="error">{error || "Project not found."}</Alert>
      </div>
    );
  }

  const boundaryItems = boundary
    ? [{ projectId: project.id, projectName: project.name, boundary }]
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={`EcoWatch — ${project.name}`}
        description={[
          [project.site_name, project.district, project.state, project.country_code]
            .filter(Boolean)
            .join(", "),
          boundary
            ? `Boundary v${boundary.version} (${boundary.calculated_area_ha.toFixed(2)} ha geometric AOI)`
            : "",
        ]
          .filter(Boolean)
          .join(" · ")}
        breadcrumbs={[
          { label: "Projects", to: "/projects" },
          { label: project.name, to: `/projects/${project.id}` },
          { label: "EcoWatch" },
        ]}
        badges={
          <>
            <StatusBadge status={project.status} />
            <RoleBadge role={project.my_role} />
          </>
        }
      />

      {/* Scientific Workspace Navigation Tabs */}
      <div
        role="tablist"
        aria-label="EcoWatch workspace sections"
        className="flex flex-wrap gap-1.5 rounded-lg border border-slate-800/90 bg-slate-950/60 p-1.5"
      >
        {[
          { key: "all", label: "Overview (All)" },
          { key: "observations", label: "Observations" },
          { key: "indices", label: "Indices" },
          { key: "reference", label: "Mangrove Reference" },
          { key: "model", label: "Model Analysis" },
          { key: "fieldtrace", label: "FieldTrace" },
          { key: "evidence", label: "Evidence" },
        ].map((t) => {
          const isActive = activeTab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => setTab(t.key)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-400 ${
                isActive
                  ? "bg-teal-950 text-teal-200 ring-1 ring-teal-700/80"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {boundaryMissing && (
        <Card className="p-6">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 text-amber-400" />
            <div>
              <h2 className="text-base font-semibold text-slate-100">
                GeoJSON Boundary Required for EcoWatch
              </h2>
              <p className="mt-1 text-sm text-slate-300">
                Satellite acquisition discovery and raster processing clip to a stored RFC 7946
                project polygon. Upload a GeoJSON Polygon or MultiPolygon on the Project Details page
                first.
              </p>
              <Link
                to={`/projects/${project.id}`}
                className="mt-3 inline-flex items-center rounded-md bg-teal-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-500"
              >
                Upload project boundary
              </Link>
            </div>
          </div>
        </Card>
      )}

      {/* Map + Raster Layer Overlay */}
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-teal-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Spatial AOI & Derived Raster Layers
            </h2>
            {activeLayerMeta && <ProvenanceBadge provenance={activeLayerMeta.provenance_class} />}
          </div>

          {selectedRun?.status === "COMPLETED" && selectedRun.available_layers.length > 0 && (
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
              <label className="flex items-center gap-2">
                <span>Opacity</span>
                <input
                  type="range"
                  min={0.2}
                  max={1}
                  step={0.05}
                  value={rasterOpacity}
                  onChange={(e) => setRasterOpacity(Number(e.target.value))}
                  aria-label="Raster overlay opacity"
                  className="accent-teal-400"
                />
              </label>
              {activeLayerMeta?.has_geotiff && (
                <a
                  href={api.getLayerUrl(project.id, selectedRun.id, activeLayerMeta.key, "tif")}
                  download
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-100 hover:bg-slate-700"
                >
                  <Download className="h-3.5 w-3.5" />
                  GeoTIFF
                </a>
              )}
            </div>
          )}
        </div>

        <div className="p-4">
          <ProjectMap
            projects={[project]}
            boundaries={boundaryItems}
            rasterOverlay={rasterOverlay}
            rasterOpacity={rasterOpacity}
            rasterResolutionLabel={
              activeLayerMeta
                ? `${activeLayerMeta.grid_resolution || "20m"} · ${activeLayerMeta.provenance_class}`
                : null
            }
            sampleTargets={sampleTargets}
            showSampleTargets={showSampleTargets}
            fieldObservations={fieldObservations}
            showFieldObservations={showFieldObservations}
            heightClassName="h-96"
          />

          {(sampleTargets.length > 0 || fieldObservations.length > 0) && (
            <div className="mt-3 flex flex-wrap items-center gap-4 rounded-md border border-slate-800 bg-slate-950/50 px-3 py-2 text-xs text-slate-300">
              {sampleTargets.length > 0 && (
                <label className="inline-flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={showSampleTargets}
                    onChange={(e) => setShowSampleTargets(e.target.checked)}
                    className="accent-sky-400"
                  />
                  <span className="inline-block h-2.5 w-2.5 rotate-45 border-2 border-sky-400 bg-slate-950" />
                  <span>Sample targets (◇ {sampleTargets.length} SAMPLE_TARGET)</span>
                </label>
              )}
              {fieldObservations.length > 0 && (
                <label className="inline-flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={showFieldObservations}
                    onChange={(e) => setShowFieldObservations(e.target.checked)}
                    className="accent-emerald-400"
                  />
                  <span className="inline-block h-2.5 w-2.5 rounded-full border border-white bg-emerald-500" />
                  <span>Field observations (● {fieldObservations.length} FIELD_REFERENCE)</span>
                </label>
              )}
            </div>
          )}

          {selectedRun?.status === "COMPLETED" && selectedRun.available_layers.length > 0 && (
            <div className="mt-4 space-y-3">
              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Map raster layers">
                {selectedRun.available_layers.map((layer) => {
                  const selected = layer.key === activeLayerKey;
                  return (
                    <button
                      key={layer.key}
                      type="button"
                      onClick={() => setActiveLayerKey(layer.key)}
                      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                        selected
                          ? "border-teal-500 bg-teal-950 text-teal-200"
                          : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700 hover:text-white"
                      }`}
                    >
                      <span>{layer.label}</span>
                      <span className="text-[10px] opacity-75">[{layer.provenance_class}]</span>
                    </button>
                  );
                })}
              </div>
              <LayerLegend layerKey={activeLayerKey} />
            </div>
          )}
        </div>
      </Card>

      {/* Acquisition Discovery & Run Trigger */}
      {boundary && showSection("observations") && (
        <Card className="p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Satellite className="h-4 w-4 text-sky-400" />
              <h2 className="text-base font-semibold text-slate-100">
                Sentinel-2 L2A Acquisition Discovery
              </h2>
              <ProvenanceBadge provenance="OBSERVED" />
            </div>
            <span className="text-xs text-slate-400">
              Provider: AWS Earth Search STAC (sentinel-2-l2a)
            </span>
          </div>

          <form onSubmit={handleSearchAcquisitions} className="grid gap-3 md:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="ecowatch-start">
                Start date
              </label>
              <Input
                id="ecowatch-start"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="ecowatch-end">
                End date
              </label>
              <Input
                id="ecowatch-end"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300" htmlFor="ecowatch-cloud">
                Max scene cloud cover (%)
              </label>
              <Input
                id="ecowatch-cloud"
                type="number"
                min={0}
                max={100}
                step={1}
                value={maxCloudCover}
                onChange={(e) => setMaxCloudCover(e.target.value)}
                required
              />
            </div>
            <div className="flex items-end">
              <Button type="submit" disabled={searching} className="w-full">
                {searching ? "Searching STAC..." : "Search Sentinel-2 L2A"}
              </Button>
            </div>
          </form>

          {searchResult && searchResult.items.length === 0 && (
            <div className="mt-4">
              <Alert variant="info">
                No Sentinel-2 L2A acquisitions matched the date range and cloud-cover threshold over
                this boundary. Try widening the dates or cloud-cover limit.
              </Alert>
            </div>
          )}

          {searchResult && searchResult.items.length > 0 && (
            <div className="mt-5 space-y-4">
              <div className="overflow-x-auto rounded-md border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                    <tr>
                      <th className="px-3 py-2 font-medium">Scene Item ID</th>
                      <th className="px-3 py-2 font-medium">Date (UTC)</th>
                      <th className="px-3 py-2 font-medium">Scene Cloud</th>
                      <th className="px-3 py-2 font-medium">AOI Overlap</th>
                      <th className="px-3 py-2 font-medium">MGRS / Baseline</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      {canRunMonitoring && <th className="px-3 py-2 font-medium">Select Pair</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {searchResult.items.map((item: StacAcquisition) => {
                      const isT1 = item.item_id === t1ItemId;
                      const isT2 = item.item_id === t2ItemId;
                      return (
                        <tr key={item.item_id} className="hover:bg-slate-900/50">
                          <td className="px-3 py-2 font-mono text-slate-200">{item.item_id}</td>
                          <td className="px-3 py-2 text-slate-300">
                            {formatShortDate(item.acquired_at)}
                          </td>
                          <td className="px-3 py-2 text-slate-300">
                            {item.cloud_cover_pct !== null
                              ? `${item.cloud_cover_pct.toFixed(2)}%`
                              : "—"}
                          </td>
                          <td className="px-3 py-2 text-slate-300">
                            {item.aoi_overlap_pct.toFixed(1)}%
                          </td>
                          <td className="px-3 py-2 text-slate-400">
                            {item.mgrs_tile || "—"} · PB {item.processing_baseline || "—"}
                          </td>
                          <td className="px-3 py-2">
                            {item.usable_for_ecowatch ? (
                              <span className="text-emerald-300">Usable</span>
                            ) : (
                              <span className="text-amber-300">
                                Missing: {item.missing_required_bands.join(", ")}
                              </span>
                            )}
                          </td>
                          {canRunMonitoring && (
                            <td className="px-3 py-2">
                              <div className="flex gap-1.5">
                                <button
                                  type="button"
                                  disabled={!item.usable_for_ecowatch}
                                  onClick={() => setT1ItemId(item.item_id)}
                                  className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                                    isT1
                                      ? "border-sky-500 bg-sky-950 text-sky-200"
                                      : "border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700 disabled:opacity-40"
                                  }`}
                                >
                                  Set t1
                                </button>
                                <button
                                  type="button"
                                  disabled={!item.usable_for_ecowatch}
                                  onClick={() => setT2ItemId(item.item_id)}
                                  className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                                    isT2
                                      ? "border-teal-500 bg-teal-950 text-teal-200"
                                      : "border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700 disabled:opacity-40"
                                  }`}
                                >
                                  Set t2
                                </button>
                              </div>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {canRunMonitoring && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-800 bg-slate-950/60 p-3.5 text-xs">
                  <div className="space-y-1">
                    <div>
                      <span className="text-slate-400">Baseline (t1): </span>
                      <span className="font-mono text-sky-300">{t1ItemId || "Not selected"}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Comparison (t2): </span>
                      <span className="font-mono text-teal-300">{t2ItemId || "Not selected"}</span>
                    </div>
                  </div>
                  <Button
                    type="button"
                    disabled={
                      runningAnalysis || !t1ItemId || !t2ItemId || t1ItemId === t2ItemId
                    }
                    onClick={handleStartRun}
                  >
                    {runningAnalysis
                      ? "Processing Sentinel-2 rasters..."
                      : "Run EcoWatch Spectral Analysis"}
                  </Button>
                </div>
              )}
            </div>
          )}
        </Card>
      )}

      {/* Monitoring Runs + Results */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-1">
          <div className="mb-3 flex items-center gap-2">
            <Activity className="h-4 w-4 text-teal-400" />
            <h2 className="text-base font-semibold text-slate-100">Monitoring Runs</h2>
          </div>

          {runs.length === 0 ? (
            <p className="text-sm text-slate-400">
              No EcoWatch runs recorded for this project yet. Search Sentinel-2 acquisitions above
              and select a t1/t2 pair to generate indicators, a PDF report, and a SHA-256 manifest.
            </p>
          ) : (
            <div className="space-y-2">
              {runs.map((run) => {
                const active = selectedRun?.id === run.id;
                return (
                  <button
                    key={run.id}
                    type="button"
                    onClick={() => projectId && loadRunDetail(projectId, run.id)}
                    className={`w-full rounded-md border p-3 text-left text-xs transition-colors ${
                      active
                        ? "border-teal-500 bg-teal-950/40 text-slate-100"
                        : "border-slate-800 bg-slate-950/40 text-slate-300 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{run.status}</span>
                      <span className="text-slate-400">Boundary v{run.boundary_version}</span>
                    </div>
                    <div className="mt-1 font-mono text-[11px] text-slate-300">
                      t1: {run.t1_item_id}
                    </div>
                    <div className="font-mono text-[11px] text-slate-300">
                      t2: {run.t2_item_id}
                    </div>
                    <div className="mt-1 text-[11px] text-slate-500">
                      {formatShortDate(run.created_at)}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        <div className="space-y-6 lg:col-span-2">
          {selectedRun && selectedRun.status === "FAILED" && (
            <Alert variant="error">
              Monitoring run failed: {selectedRun.error_message || "Unknown error"}
            </Alert>
          )}

          {selectedRun && selectedRun.status === "COMPLETED" && selectedRun.results && (
            <>
              {/* Spectral Indicators & Temporal Change */}
              {showSection("indices") && <Card className="p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h2 className="text-base font-semibold text-slate-100">
                      Spectral Indicators & Temporal Change
                    </h2>
                    <ProvenanceBadge provenance="DERIVED" />
                  </div>
                  <span className="text-xs text-slate-400">
                    {selectedRun.results.analysis_crs} · {selectedRun.results.output_resolution_m} m
                    common grid · SCL-valid observation coverage
                  </span>
                </div>

                <Alert variant="info">
                  <strong>{selectedRun.results.change.classification_note}</strong> Temporal
                  SCL-valid intersection:{" "}
                  {(selectedRun.results.change.compared_aoi_fraction * 100).toFixed(2)}% of AOI (
                  {selectedRun.results.change.compared_area_ha.toFixed(2)} ha; not guaranteed
                  cloud-free). {selectedRun.results.change.threshold_convention_note}
                </Alert>

                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <div className="rounded-md border border-slate-800 bg-slate-950/60 p-4 text-xs">
                    <div className="font-semibold text-slate-100">NDVI (Greenness Response)</div>
                    <dl className="mt-2 space-y-1 text-slate-300">
                      <div className="flex justify-between">
                        <dt className="text-slate-400">t1 mean / median:</dt>
                        <dd className="font-mono">
                          {formatNumber(selectedRun.results.t1.ndvi.mean)} /{" "}
                          {formatNumber(selectedRun.results.t1.ndvi.median)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">t2 mean / median:</dt>
                        <dd className="font-mono">
                          {formatNumber(selectedRun.results.t2.ndvi.mean)} /{" "}
                          {formatNumber(selectedRun.results.t2.ndvi.median)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">ΔNDVI mean / median:</dt>
                        <dd className="font-mono text-teal-300">
                          {formatNumber(selectedRun.results.change.ndvi_change.mean_delta)} /{" "}
                          {formatNumber(selectedRun.results.change.ndvi_change.median_delta)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">+Δ / -Δ / stable (ha):</dt>
                        <dd className="font-mono">
                          {selectedRun.results.change.ndvi_change.positive_change_area_ha.toFixed(1)}{" "}
                          /{" "}
                          {selectedRun.results.change.ndvi_change.negative_change_area_ha.toFixed(1)}{" "}
                          / {selectedRun.results.change.ndvi_change.stable_area_ha.toFixed(1)}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div className="rounded-md border border-slate-800 bg-slate-950/60 p-4 text-xs">
                    <div className="font-semibold text-slate-100">
                      NDMI (Canopy Water Content)
                    </div>
                    <dl className="mt-2 space-y-1 text-slate-300">
                      <div className="flex justify-between">
                        <dt className="text-slate-400">t1 mean / median:</dt>
                        <dd className="font-mono">
                          {formatNumber(selectedRun.results.t1.ndmi.mean)} /{" "}
                          {formatNumber(selectedRun.results.t1.ndmi.median)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">t2 mean / median:</dt>
                        <dd className="font-mono">
                          {formatNumber(selectedRun.results.t2.ndmi.mean)} /{" "}
                          {formatNumber(selectedRun.results.t2.ndmi.median)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">ΔNDMI mean / median:</dt>
                        <dd className="font-mono text-teal-300">
                          {formatNumber(selectedRun.results.change.ndmi_change.mean_delta)} /{" "}
                          {formatNumber(selectedRun.results.change.ndmi_change.median_delta)}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-400">+Δ / -Δ / stable (ha):</dt>
                        <dd className="font-mono">
                          {selectedRun.results.change.ndmi_change.positive_change_area_ha.toFixed(1)}{" "}
                          /{" "}
                          {selectedRun.results.change.ndmi_change.negative_change_area_ha.toFixed(1)}{" "}
                          / {selectedRun.results.change.ndmi_change.stable_area_ha.toFixed(1)}
                        </dd>
                      </div>
                    </dl>
                  </div>
                </div>

                {selectedRun.results.t1.ndvi.by_scl_class && (
                  <div className="mt-4 overflow-x-auto rounded-md border border-slate-800">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                        <tr>
                          <th className="px-3 py-2 font-medium">
                            SCL-Valid Stratum (Water Separated from Vegetation)
                          </th>
                          <th className="px-3 py-2 font-medium">t1 Area / NDVI Mean</th>
                          <th className="px-3 py-2 font-medium">t2 Area / NDVI Mean</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70 text-slate-300">
                        {[
                          { key: "4_vegetation", label: "SCL 4 — Vegetation" },
                          { key: "5_not_vegetated", label: "SCL 5 — Non-vegetated (bare/mudflat)" },
                          { key: "6_water", label: "SCL 6 — Water (tidal creek/estuary)" },
                        ].map(({ key, label }) => {
                          const s1 = selectedRun.results?.t1.ndvi.by_scl_class?.[key];
                          const s2 = selectedRun.results?.t2.ndvi.by_scl_class?.[key];
                          if (!s1 && !s2) return null;
                          return (
                            <tr key={key}>
                              <td className="px-3 py-1.5 font-medium text-slate-200">{label}</td>
                              <td className="px-3 py-1.5 font-mono">
                                {s1 ? `${s1.area_ha.toFixed(1)} ha / ${s1.mean.toFixed(4)}` : "—"}
                              </td>
                              <td className="px-3 py-1.5 font-mono">
                                {s2 ? `${s2.area_ha.toFixed(1)} ha / ${s2.mean.toFixed(4)}` : "—"}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}

                {selectedRun.warnings.length > 0 && (
                  <div className="mt-4 rounded-md border border-slate-800 bg-slate-950/40 p-3.5 text-xs text-slate-300">
                    <div className="mb-1.5 font-semibold text-slate-200">
                      Methodological Limitations & Confounders
                    </div>
                    <ul className="list-disc space-y-1 pl-4 text-slate-400">
                      {selectedRun.warnings.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </Card>}

              {/* External GMW Reference Extent & Transitions */}
              {showSection("reference") && selectedRun.results.gmw_reference && (
                <Card className="p-5">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-semibold text-slate-100">
                        External Mangrove Reference Extent —{" "}
                        {selectedRun.results.gmw_reference.dataset_name}{" "}
                        {selectedRun.results.gmw_reference.dataset_release}
                      </h2>
                      <ProvenanceBadge provenance="REFERENCE_PRODUCT" />
                    </div>
                    <span className="text-xs text-slate-400">
                      DOI: {selectedRun.results.gmw_reference.doi} · Source ~
                      {selectedRun.results.gmw_reference.source_resolution_m ?? 30} m (
                      {selectedRun.results.gmw_reference.license ?? "CC-BY-4.0"})
                    </span>
                  </div>

                  {selectedRun.results.gmw_reference.status === "UNAVAILABLE" ? (
                    <Alert variant="info">
                      {selectedRun.results.gmw_reference.reason ||
                        "GMW reference data unavailable for this AOI."}
                    </Alert>
                  ) : (
                    <>
                      <Alert variant="info">
                        <strong>
                          {selectedRun.results.gmw_reference.interpretation_label ||
                            "GMW-reported mapped extent and mapped extent transitions."}
                        </strong>{" "}
                        Global product accuracy is not Ansure Creek site accuracy.
                      </Alert>

                      <div className="mt-4 grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-5">
                        <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                          <div className="text-slate-400">
                            Mapped {selectedRun.results.gmw_reference.year_t1 ?? 2023}
                          </div>
                          <div className="mt-1 font-mono text-sm font-semibold text-emerald-300">
                            {selectedRun.results.gmw_reference.mapped_extent_2023_ha?.toFixed(2) ??
                              "—"}{" "}
                            ha
                          </div>
                          <div className="mt-0.5 text-[11px] text-slate-500">
                            Geodesic:{" "}
                            {selectedRun.results.gmw_reference.geodesic_vector_summary?.year_t1_ha?.toFixed(
                              2
                            ) ?? "—"}{" "}
                            ha
                          </div>
                        </div>

                        <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                          <div className="text-slate-400">
                            Mapped {selectedRun.results.gmw_reference.year_t2 ?? 2025}
                          </div>
                          <div className="mt-1 font-mono text-sm font-semibold text-teal-300">
                            {selectedRun.results.gmw_reference.mapped_extent_2025_ha?.toFixed(2) ??
                              "—"}{" "}
                            ha
                          </div>
                          <div className="mt-0.5 text-[11px] text-slate-500">
                            Geodesic:{" "}
                            {selectedRun.results.gmw_reference.geodesic_vector_summary?.year_t2_ha?.toFixed(
                              2
                            ) ?? "—"}{" "}
                            ha
                          </div>
                        </div>

                        <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                          <div className="text-slate-400">Persistent (Both)</div>
                          <div className="mt-1 font-mono text-sm font-semibold text-slate-100">
                            {selectedRun.results.gmw_reference.intersection_persistent_ha?.toFixed(
                              2
                            ) ?? "—"}{" "}
                            ha
                          </div>
                          <div className="mt-0.5 text-[11px] text-slate-500">
                            30 m comparison grid
                          </div>
                        </div>

                        <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                          <div className="text-slate-400">Mapped Gain (2025 only)</div>
                          <div className="mt-1 font-mono text-sm font-semibold text-sky-300">
                            +
                            {selectedRun.results.gmw_reference.product_mapped_gain_ha?.toFixed(2) ??
                              "0.00"}{" "}
                            ha
                          </div>
                          <div className="mt-0.5 text-[11px] text-slate-500">
                            Not verified restoration
                          </div>
                        </div>

                        <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                          <div className="text-slate-400">Mapped Loss (2023 only)</div>
                          <div className="mt-1 font-mono text-sm font-semibold text-rose-300">
                            -
                            {selectedRun.results.gmw_reference.product_mapped_loss_ha?.toFixed(2) ??
                              "0.00"}{" "}
                            ha
                          </div>
                          <div className="mt-0.5 text-[11px] text-slate-500">
                            Not verified degradation
                          </div>
                        </div>
                      </div>
                    </>
                  )}
                </Card>
              )}

              {/* Mangrove-Stratified Spectral Comparison */}
              {showSection("reference") && selectedRun.results.mangrove_stratified && (
                <Card className="p-5">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-semibold text-slate-100">
                        Mangrove-Stratified Spectral Comparison (30 m Comparison Grid)
                      </h2>
                      <ProvenanceBadge provenance="DERIVED" />
                    </div>
                    <span className="text-xs text-slate-400">
                      {selectedRun.results.mangrove_stratified.comparison_grid_crs} ·{" "}
                      {selectedRun.results.mangrove_stratified.comparison_grid_resolution_m} m
                      grid (categorical nearest + reflectance average)
                    </span>
                  </div>

                  <div className="overflow-x-auto rounded-md border border-slate-800">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                        <tr>
                          <th className="px-3 py-2 font-medium">Reference Stratum</th>
                          <th className="px-3 py-2 font-medium">Valid Area (t1 / t2 ha)</th>
                          <th className="px-3 py-2 font-medium">NDVI (t1 → t2 / Δmean)</th>
                          <th className="px-3 py-2 font-medium">NDMI (t1 → t2 / Δmean)</th>
                          <th className="px-3 py-2 font-medium">Missing Obs.</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70 text-slate-300">
                        {[
                          { key: "persistent_mangrove", label: "Persistent Mangrove (2023∩2025)" },
                          { key: "gmw_2023_mangrove", label: "GMW 2023 Mangrove Extent" },
                          { key: "gmw_2025_mangrove", label: "GMW 2025 Mangrove Extent" },
                          { key: "gmw_mapped_gain", label: "GMW Mapped Gain (2025 only)" },
                          { key: "gmw_mapped_loss", label: "GMW Mapped Loss (2023 only)" },
                          {
                            key: "non_mangrove_terrestrial",
                            label: "Non-Mangrove Terrestrial (SCL 4/5)",
                          },
                          { key: "open_water", label: "Open Water (SCL 6)" },
                          { key: "unmapped_or_invalid", label: "Unmapped / Invalid Observations" },
                        ].map(({ key, label }) => {
                          const s = selectedRun.results?.mangrove_stratified?.strata?.[key];
                          if (!s || s.stratum_total_pixels === 0) return null;
                          return (
                            <tr key={key} title={s.interpretation_note}>
                              <td className="px-3 py-2 font-medium text-slate-200">{label}</td>
                              <td className="px-3 py-2 font-mono">
                                {s.t1.valid_area_ha.toFixed(2)} / {s.t2.valid_area_ha.toFixed(2)}
                              </td>
                              <td className="px-3 py-2 font-mono">
                                {formatNumber(s.t1.ndvi_mean, 3)} →{" "}
                                {formatNumber(s.t2.ndvi_mean, 3)} (
                                {formatNumber(s.temporal_delta.ndvi_mean_delta, 3)})
                              </td>
                              <td className="px-3 py-2 font-mono">
                                {formatNumber(s.t1.ndmi_mean, 3)} →{" "}
                                {formatNumber(s.t2.ndmi_mean, 3)} (
                                {formatNumber(s.temporal_delta.ndmi_mean_delta, 3)})
                              </td>
                              <td className="px-3 py-2 font-mono text-slate-400">
                                {(s.temporal_delta.missing_observation_fraction * 100).toFixed(1)}%
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}

              {/* Model Readiness & Exploratory Habitat Inference */}
              {showSection("model") && selectedRun.model_info && (
                <Card className="p-5">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Cpu className="h-4 w-4 text-indigo-400" />
                      <h2 className="text-base font-semibold text-slate-100">
                        Inherited Habitat Classification Model (U-Net / ResNet-34)
                      </h2>
                      <ProvenanceBadge provenance="MODEL_DERIVED" />
                    </div>
                    <span
                      className={`rounded border px-2 py-0.5 font-mono text-xs ${
                        selectedRun.model_info.status === "COMPLETED"
                          ? "border-emerald-700/70 bg-emerald-950/60 text-emerald-300"
                          : "border-amber-700/70 bg-amber-950/60 text-amber-300"
                      }`}
                    >
                      {selectedRun.model_info.status}
                    </span>
                  </div>

                  {selectedRun.model_info.status === "COMPLETED" && (
                    <div className="mb-3">
                      <Alert variant="info">
                        <strong>Exploratory Research Inference Only:</strong> Classification outputs on{" "}
                        {selectedRun.model_info.grid_resolution_m ?? 10} m{" "}
                        {selectedRun.model_info.grid_crs ?? selectedRun.analysis_crs} reflect learned
                        GMW v3 ∩ WorldCover patterns and S1 RTC/Murray/NASADEM priors — not verified
                        local extent or ground truth.
                      </Alert>
                    </div>
                  )}

                  <p className="text-xs leading-relaxed text-slate-300">
                    {selectedRun.model_info.reason}
                  </p>

                  <div className="mt-3 grid gap-2 text-xs text-slate-400 sm:grid-cols-2">
                    <div>
                      Checkpoint:{" "}
                      <span className="font-mono text-slate-200">
                        {selectedRun.model_info.checkpoint_filename}
                      </span>{" "}
                      ({selectedRun.model_info.arch} / {selectedRun.model_info.encoder})
                    </div>
                    <div className="truncate">
                      SHA-256:{" "}
                      <span className="font-mono text-slate-200">
                        {selectedRun.model_info.checkpoint_sha256 || "Not present"}
                      </span>
                    </div>
                  </div>

                  {selectedRun.model_info.status === "COMPLETED" &&
                    selectedRun.model_info.class_summary && (
                      <div className="mt-4 space-y-4">
                        {selectedRun.model_info.confidence_summary && (
                          <div className="grid gap-3 text-xs sm:grid-cols-4">
                            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                              <div className="text-slate-400">Mean Confidence</div>
                              <div className="mt-1 font-mono text-sm font-semibold text-emerald-300">
                                {formatNumber(
                                  selectedRun.model_info.confidence_summary.mean_pct,
                                  1
                                )}
                                %
                              </div>
                            </div>
                            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                              <div className="text-slate-400">Median Confidence</div>
                              <div className="mt-1 font-mono text-sm font-semibold text-teal-300">
                                {formatNumber(
                                  selectedRun.model_info.confidence_summary.median_pct,
                                  1
                                )}
                                %
                              </div>
                            </div>
                            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                              <div className="text-slate-400">Pixels ≥ 70% Conf.</div>
                              <div className="mt-1 font-mono text-sm font-semibold text-slate-100">
                                {formatNumber(
                                  selectedRun.model_info.confidence_summary.pct_pixels_ge_70,
                                  1
                                )}
                                %
                              </div>
                            </div>
                            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
                              <div className="text-slate-400">Valid 10 m Area</div>
                              <div className="mt-1 font-mono text-sm font-semibold text-slate-100">
                                {formatNumber(selectedRun.model_info.valid_predicted_area_ha, 2)} ha
                              </div>
                            </div>
                          </div>
                        )}

                        <div className="overflow-x-auto rounded-md border border-slate-800">
                          <table className="w-full text-left text-xs">
                            <thead className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                              <tr>
                                <th className="px-3 py-2 font-medium">Habitat Class (10 m Grid)</th>
                                <th className="px-3 py-2 font-medium">Predicted Area</th>
                                <th className="px-3 py-2 font-medium">Share</th>
                                <th className="px-3 py-2 font-medium">Confidence (Mean / Med)</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800/70 text-slate-300">
                              {selectedRun.model_info.class_summary.map((clsItem) => (
                                <tr key={clsItem.id}>
                                  <td className="px-3 py-1.5 font-medium text-slate-200">
                                    <span className="inline-flex items-center gap-2">
                                      <span
                                        className="inline-block h-2.5 w-2.5 rounded-sm"
                                        style={{ backgroundColor: clsItem.color }}
                                      />
                                      {clsItem.name}
                                    </span>
                                  </td>
                                  <td className="px-3 py-1.5 font-mono">
                                    {clsItem.area_ha.toFixed(2)} ha
                                  </td>
                                  <td className="px-3 py-1.5 font-mono">
                                    {clsItem.share_of_valid_pct.toFixed(2)}%
                                  </td>
                                  <td className="px-3 py-1.5 font-mono text-slate-400">
                                    {clsItem.confidence_mean_pct !== null
                                      ? `${clsItem.confidence_mean_pct.toFixed(1)}% / ${clsItem.confidence_median_pct?.toFixed(1) ?? "—"}%`
                                      : "—"}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>

                        {selectedRun.model_info.gmw_exploratory_comparison &&
                          selectedRun.model_info.gmw_exploratory_comparison.both_mangrove_ha !==
                            undefined && (
                            <div className="rounded-md border border-slate-800 bg-slate-950/40 p-3.5 text-xs">
                              <div className="font-semibold text-slate-100">
                                Exploratory Agreement vs GMW v4.1.12 (
                                {selectedRun.model_info.gmw_exploratory_comparison.gmw_year_compared}{" "}
                                · 30 m Mode Grid)
                              </div>
                              <p className="mt-1 text-[11px] text-slate-400">
                                {selectedRun.model_info.gmw_exploratory_comparison.disclaimer}
                              </p>
                              <div className="mt-2.5 grid gap-2 sm:grid-cols-4">
                                <div>
                                  <span className="text-slate-400">Both Mangrove: </span>
                                  <span className="font-mono text-emerald-300">
                                    {selectedRun.model_info.gmw_exploratory_comparison.both_mangrove_ha?.toFixed(
                                      2
                                    )}{" "}
                                    ha
                                  </span>
                                </div>
                                <div>
                                  <span className="text-slate-400">U-Net Only: </span>
                                  <span className="font-mono text-sky-300">
                                    {selectedRun.model_info.gmw_exploratory_comparison.unet_only_mangrove_ha?.toFixed(
                                      2
                                    )}{" "}
                                    ha
                                  </span>
                                </div>
                                <div>
                                  <span className="text-slate-400">GMW Only: </span>
                                  <span className="font-mono text-amber-300">
                                    {selectedRun.model_info.gmw_exploratory_comparison.gmw_only_mangrove_ha?.toFixed(
                                      2
                                    )}{" "}
                                    ha
                                  </span>
                                </div>
                                <div>
                                  <span className="text-slate-400">Jaccard IoU / Agree: </span>
                                  <span className="font-mono text-slate-200">
                                    {selectedRun.model_info.gmw_exploratory_comparison.jaccard_iou?.toFixed(
                                      3
                                    )}{" "}
                                    /{" "}
                                    {selectedRun.model_info.gmw_exploratory_comparison.binary_spatial_agreement_pct?.toFixed(
                                      1
                                    )}
                                    %
                                  </span>
                                </div>
                              </div>
                            </div>
                          )}
                      </div>
                    )}

                  {selectedRun.model_info.readiness_matrix &&
                    selectedRun.model_info.readiness_matrix.length > 0 && (
                      <details className="mt-4 rounded-md border border-slate-800 bg-slate-950/40 p-3 text-xs">
                        <summary className="cursor-pointer font-semibold text-slate-200">
                          25-Feature Model Input Readiness Matrix (
                          {
                            selectedRun.model_info.readiness_matrix.filter(
                              (r) => r.status === "AVAILABLE"
                            ).length
                          }
                          /25 AVAILABLE)
                        </summary>
                        <div className="mt-3 max-h-64 overflow-auto">
                          <table className="w-full text-left text-[11px]">
                            <thead className="border-b border-slate-800 text-slate-400">
                              <tr>
                                <th className="py-1 pr-2">#</th>
                                <th className="py-1 pr-2">Feature</th>
                                <th className="py-1 pr-2">Status</th>
                                <th className="py-1 pr-2">Native → Target</th>
                                <th className="py-1 pr-2">Coverage</th>
                                <th className="py-1">Source Asset</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800/60 text-slate-300">
                              {selectedRun.model_info.readiness_matrix.map((row) => (
                                <tr key={row.feature}>
                                  <td className="py-1 pr-2 font-mono text-slate-500">
                                    {row.position}
                                  </td>
                                  <td className="py-1 pr-2 font-mono font-medium text-slate-200">
                                    {row.feature}
                                  </td>
                                  <td className="py-1 pr-2">
                                    <span
                                      className={
                                        row.status === "AVAILABLE"
                                          ? "text-emerald-300"
                                          : "text-amber-300"
                                      }
                                    >
                                      {row.status}
                                    </span>
                                  </td>
                                  <td className="py-1 pr-2 font-mono text-slate-400">
                                    {row.original_resolution_m}m → {row.target_grid_resolution_m}m
                                  </td>
                                  <td className="py-1 pr-2 font-mono">
                                    {(row.valid_coverage * 100).toFixed(1)}%
                                  </td>
                                  <td className="py-1 truncate font-mono text-slate-400">
                                    {row.asset_identifier}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </details>
                    )}

                  {selectedRun.model_info.limitations &&
                    selectedRun.model_info.limitations.length > 0 && (
                      <ul className="mt-3 list-disc space-y-1 pl-4 text-[11px] text-slate-400">
                        {selectedRun.model_info.limitations.map((lim) => (
                          <li key={lim}>{lim}</li>
                        ))}
                      </ul>
                    )}
                </Card>
              )}

              {/* Model Assessment & Field Validation */}
              {(showSection("model") || showSection("fieldtrace")) && selectedRun.model_info && (
                <ModelAssessmentSection
                  projectId={project.id}
                  run={selectedRun}
                  canImport={Boolean(canRunMonitoring)}
                  canReview={
                    user?.system_role === "ADMIN" ||
                    project.my_role === "OWNER" ||
                    project.my_role === "REVIEWER" ||
                    project.my_role === "ADMIN"
                  }
                  sampleTargets={sampleTargets}
                  onObservationsChanged={() => void refreshFieldPins(project.id, selectedRun)}
                />
              )}

              {/* Evidence Report & Integrity Verification */}
              {showSection("evidence") && <Card className="p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-emerald-400" />
                    <h2 className="text-base font-semibold text-slate-100">
                      Evidence Package & Integrity Verification
                    </h2>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {selectedRun.report_available && (
                      <a
                        href={api.getReportUrl(project.id, selectedRun.id)}
                        download
                        className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700"
                      >
                        <FileText className="h-3.5 w-3.5" />
                        Download PDF Report
                      </a>
                    )}
                    {selectedRun.manifest_available && (
                      <a
                        href={api.getManifestUrl(project.id, selectedRun.id)}
                        download
                        className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download Evidence Manifest (JSON)
                      </a>
                    )}
                    {selectedRun.manifest_available && (
                      <Button
                        type="button"
                        variant="primary"
                        disabled={verifying}
                        onClick={handleVerifyIntegrity}
                        className="px-3 py-1.5 text-xs"
                      >
                        {verifying ? "Verifying SHA-256..." : "Verify Evidence Integrity"}
                      </Button>
                    )}
                  </div>
                </div>

                {selectedRun.manifest_sha256 && (
                  <p className="text-xs text-slate-400">
                    Recorded Manifest SHA-256:{" "}
                    <span className="font-mono text-slate-200">{selectedRun.manifest_sha256}</span>
                  </p>
                )}

                {verification && (
                  <div className="mt-4 space-y-3">
                    {verification.verified ? (
                      <Alert variant="success">
                        <div className="flex items-center gap-2 font-medium">
                          <CheckCircle2 className="h-4 w-4" />
                          <span>
                            Integrity Verified: {verification.valid_artifacts} /{" "}
                            {verification.total_artifacts} evidence artifacts match SHA-256.
                          </span>
                        </div>
                      </Alert>
                    ) : (
                      <Alert variant="error">
                        Integrity Check Failed: {verification.mismatched_artifacts.length}{" "}
                        mismatched, {verification.missing_artifacts.length} missing artifacts.
                      </Alert>
                    )}
                  </div>
                )}
              </Card>}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
