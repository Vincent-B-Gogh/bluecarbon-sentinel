import { ClipboardCheck, Download, MapPin, PlusCircle, Upload } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, Input, ProvenanceBadge } from "../../components/ui/Primitives";
import { ApiError, api } from "../../services/api";
import type {
  FieldReferenceEvaluationResult,
  FieldReferenceImportSummary,
  FieldReferenceRecord,
  FieldValidationEligibilitySummary,
  MonitoringRunDetail,
  SampleTargetFeature,
} from "../../types/api";

interface ModelAssessmentSectionProps {
  projectId: string;
  run: MonitoringRunDetail;
  canImport: boolean;
  canReview?: boolean;
  sampleTargets?: SampleTargetFeature[];
  onObservationsChanged?: () => void;
}

function fmt(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toFixed(digits);
}

export function ModelAssessmentSection({
  projectId,
  run,
  canImport,
  canReview = false,
  sampleTargets = [],
  onObservationsChanged,
}: ModelAssessmentSectionProps) {
  const evaluation = run.model_info?.evaluation ?? null;
  const samplingPlan = run.model_info?.sampling_plan ?? null;

  const [eligibility, setEligibility] = useState<FieldValidationEligibilitySummary | null>(null);
  const [references, setReferences] = useState<FieldReferenceRecord[]>([]);
  const [importing, setImporting] = useState(false);
  const [importSummary, setImportSummary] = useState<FieldReferenceImportSummary | null>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [importFormat, setImportFormat] = useState<"csv" | "geojson">("csv");

  const [filterMethod, setFilterMethod] = useState<string>("");
  const [filterStatus, setFilterStatus] = useState<string>("");
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [creating, setCreating] = useState(false);
  const [obsForm, setObsForm] = useState({
    observation_id: "",
    observation_date: "2025-12-29",
    latitude: "",
    longitude: "",
    observed_habitat_class: "mangrove",
    observation_method: "FIELD_VISIT",
    observer_or_source: "",
    positional_accuracy_m: "",
    sample_id: "",
    notes: "",
  });

  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [fieldEval, setFieldEval] = useState<FieldReferenceEvaluationResult | null>(null);
  const [stratumFilter, setStratumFilter] = useState<string>("");

  const loadFieldReferences = useCallback(async () => {
    try {
      const [elig, list] = await Promise.all([
        api.getFieldValidationEligibility(projectId),
        api.listFieldReferences(projectId, {
          review_status: filterStatus || undefined,
          observation_method: filterMethod || undefined,
        }),
      ]);
      setEligibility(elig);
      setReferences(list);
    } catch {
      // Non-fatal in case user lacks access or endpoint is unavailable in older mocks
    }
  }, [projectId, filterStatus, filterMethod]);

  useEffect(() => {
    void loadFieldReferences();
  }, [loadFieldReferences]);

  async function handleImport(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setImporting(true);
    setImportError(null);
    setImportSummary(null);
    try {
      const res = await api.importFieldReferences(projectId, file, importFormat);
      setImportSummary(res);
      await loadFieldReferences();
      onObservationsChanged?.();
    } catch (err) {
      setImportError(err instanceof ApiError ? err.message : "Field reference import failed.");
    } finally {
      setImporting(false);
      e.target.value = "";
    }
  }

  async function handleCreateObservation(e: React.FormEvent) {
    e.preventDefault();
    setCreating(true);
    setImportError(null);
    try {
      const lat = Number(obsForm.latitude);
      const lon = Number(obsForm.longitude);
      const acc =
        obsForm.positional_accuracy_m.trim() !== ""
          ? Number(obsForm.positional_accuracy_m)
          : null;
      await api.createFieldReference(projectId, {
        observation_id: obsForm.observation_id.trim(),
        observation_date: obsForm.observation_date,
        latitude: lat,
        longitude: lon,
        observed_habitat_class: obsForm.observed_habitat_class,
        observation_method: obsForm.observation_method,
        observer_or_source: obsForm.observer_or_source.trim(),
        positional_accuracy_m: acc,
        sample_id: obsForm.sample_id.trim() || null,
        monitoring_run_id: run.id,
        notes: obsForm.notes.trim() || null,
      });
      setObsForm({
        ...obsForm,
        observation_id: "",
        latitude: "",
        longitude: "",
        positional_accuracy_m: "",
        notes: "",
      });
      setShowCreateForm(false);
      await loadFieldReferences();
      onObservationsChanged?.();
    } catch (err) {
      setImportError(err instanceof ApiError ? err.message : "Failed to save field observation.");
    } finally {
      setCreating(false);
    }
  }

  async function handleReview(refId: string, decision: "ACCEPTED" | "REJECTED") {
    setReviewError(null);
    try {
      await api.reviewFieldReference(projectId, refId, {
        review_status: decision,
        review_notes: reviewNotes[refId] || null,
      });
      await loadFieldReferences();
      onObservationsChanged?.();
    } catch (err) {
      setReviewError(err instanceof ApiError ? err.message : "Review update failed.");
    }
  }

  async function handleRunFieldEvaluation() {
    setEvaluating(true);
    setReviewError(null);
    try {
      const res = await api.evaluateFieldReferences(projectId, run.id);
      setFieldEval(res);
    } catch (err) {
      setReviewError(err instanceof ApiError ? err.message : "Field evaluation failed.");
    } finally {
      setEvaluating(false);
    }
  }

  return (
    <Card className="p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ClipboardCheck className="h-4 w-4 text-teal-400" />
          <h2 className="text-base font-semibold text-slate-100">
            Model Assessment & Field Validation
          </h2>
          <ProvenanceBadge provenance="MODEL_DERIVED" />
        </div>
        <span className="rounded border border-amber-700/70 bg-amber-950/60 px-2 py-0.5 font-mono text-[11px] text-amber-300">
          {eligibility?.status ??
            evaluation?.local_field_validation_status ??
            "LOCAL_FIELD_VALIDATION_UNAVAILABLE"}
        </span>
      </div>

      <Alert variant="info">
        <strong>Exploratory agreement with GMW reference product:</strong> GMW v4.1.12 is an
        independent external mapping product (~30 m), NOT field ground truth. Overall pixel
        agreement is inflated by non-mangrove dominance — evaluate IoU, Dice/F1, precision, recall,
        and balanced accuracy instead.
      </Alert>

      {evaluation && (
        <div className="mt-4 space-y-4">
          {/* Reconciled Native 10m vs Comparison 30m Areas */}
          <div className="grid gap-3 text-xs sm:grid-cols-4">
            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Native 10 m U-Net</div>
              <div className="mt-1 font-mono text-sm font-semibold text-emerald-300">
                {evaluation.area_reconciliation.native_10m_grid.mangrove_area_ha.toFixed(2)} ha
              </div>
              <div className="text-[11px] text-slate-500">
                {evaluation.area_reconciliation.native_10m_grid.mangrove_pixels.toLocaleString()} px
              </div>
            </div>
            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">30 m Mode Grid U-Net</div>
              <div className="mt-1 font-mono text-sm font-semibold text-sky-300">
                {evaluation.area_reconciliation.comparison_30m_grid.unet_mangrove_area_ha.toFixed(
                  2
                )}{" "}
                ha
              </div>
              <div className="text-[11px] text-slate-500">
                Δ {evaluation.area_reconciliation.difference_30m_minus_10m_ha.toFixed(2)} ha vs 10 m
              </div>
            </div>
            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">30 m GMW Reference</div>
              <div className="mt-1 font-mono text-sm font-semibold text-teal-300">
                {evaluation.area_reconciliation.comparison_30m_grid.gmw_reference_area_ha.toFixed(
                  2
                )}{" "}
                ha
              </div>
              <div className="text-[11px] text-slate-500">
                {evaluation.area_reconciliation.comparison_30m_grid.gmw_reference_pixels} px
              </div>
            </div>
            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-slate-400">Valid Compared Area</div>
              <div className="mt-1 font-mono text-sm font-semibold text-slate-100">
                {evaluation.area_reconciliation.comparison_30m_grid.valid_compared_area_ha.toFixed(
                  2
                )}{" "}
                ha
              </div>
              <div className="text-[11px] text-slate-500">
                {evaluation.binary_confusion_matrix.reconciled ? "Reconciled" : "Check mask"}
              </div>
            </div>
          </div>

          {/* Confusion Matrix & Agreement Metrics */}
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3 text-xs">
              <div className="mb-2 font-semibold text-slate-200">
                Binary Confusion Matrix (30 m Pixels)
              </div>
              <table className="w-full text-left">
                <thead className="text-slate-400">
                  <tr>
                    <th className="py-1" />
                    <th className="py-1">GMW Mangrove</th>
                    <th className="py-1">GMW Non-Mangrove</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 font-mono text-slate-200">
                  <tr>
                    <td className="py-1.5 font-sans text-slate-400">U-Net Mangrove</td>
                    <td className="py-1.5 text-emerald-300">
                      TP {evaluation.binary_confusion_matrix.counts.true_positive_px}
                    </td>
                    <td className="py-1.5 text-sky-300">
                      FP {evaluation.binary_confusion_matrix.counts.false_positive_px}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-1.5 font-sans text-slate-400">U-Net Non-Mangrove</td>
                    <td className="py-1.5 text-rose-300">
                      FN {evaluation.binary_confusion_matrix.counts.false_negative_px}
                    </td>
                    <td className="py-1.5 text-slate-300">
                      TN {evaluation.binary_confusion_matrix.counts.true_negative_px}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div className="rounded-md border border-slate-800 bg-slate-950/60 p-3 text-xs">
              <div className="mb-2 font-semibold text-slate-200">
                Exploratory Agreement Metrics
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-slate-300 tabular-nums">
                <dt className="text-slate-400">IoU (Jaccard):</dt>
                <dd className="font-mono text-emerald-300">
                  {fmt(evaluation.binary_confusion_matrix.metrics.iou)}
                </dd>
                <dt className="text-slate-400">Dice / F1:</dt>
                <dd className="font-mono">
                  {fmt(evaluation.binary_confusion_matrix.metrics.dice_f1)}
                </dd>
                <dt className="text-slate-400">Ref-Pos Precision:</dt>
                <dd className="font-mono">
                  {fmt(evaluation.binary_confusion_matrix.metrics.reference_positive_precision)}
                </dd>
                <dt className="text-slate-400">Ref-Pos Recall:</dt>
                <dd className="font-mono">
                  {fmt(evaluation.binary_confusion_matrix.metrics.reference_positive_recall)}
                </dd>
                <dt className="text-slate-400">Balanced Accuracy:</dt>
                <dd className="font-mono">
                  {fmt(evaluation.binary_confusion_matrix.metrics.balanced_accuracy)}
                </dd>
                <dt className="text-slate-400">Overall (imbalanced):</dt>
                <dd className="font-mono text-slate-400">
                  {fmt(evaluation.binary_confusion_matrix.metrics.overall_pixel_agreement)}
                </dd>
              </dl>
            </div>
          </div>

          {/* Visual Mangrove Overlap & Disagreement Proportion Bar */}
          {(() => {
            const tp = evaluation.binary_confusion_matrix.areas_ha.true_positive_ha;
            const fp = evaluation.binary_confusion_matrix.areas_ha.false_positive_ha;
            const fn = evaluation.binary_confusion_matrix.areas_ha.false_negative_ha;
            const union = tp + fp + fn;
            if (union <= 0) return null;
            return (
              <div className="rounded-md border border-slate-800 bg-slate-950/50 p-3 text-xs">
                <div className="mb-1.5 flex items-center justify-between text-[11px]">
                  <span className="font-semibold text-slate-200">
                    Mangrove-Union Overlap Composition ({union.toFixed(2)} ha)
                  </span>
                  <span className="text-slate-400 tabular-nums">
                    IoU {fmt(evaluation.binary_confusion_matrix.metrics.iou)}
                  </span>
                </div>
                <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="bg-emerald-500 transition-all"
                    style={{ width: `${(tp / union) * 100}%` }}
                    title={`Both Mangrove (TP): ${tp.toFixed(2)} ha`}
                  />
                  <div
                    className="bg-sky-500 transition-all"
                    style={{ width: `${(fp / union) * 100}%` }}
                    title={`U-Net Only (FP): ${fp.toFixed(2)} ha`}
                  />
                  <div
                    className="bg-rose-500 transition-all"
                    style={{ width: `${(fn / union) * 100}%` }}
                    title={`GMW Only (FN): ${fn.toFixed(2)} ha`}
                  />
                </div>
                <div className="mt-2 flex flex-wrap gap-4 text-[11px] text-slate-300 tabular-nums">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
                    Both: {tp.toFixed(2)} ha ({((tp / union) * 100).toFixed(1)}%)
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-sm bg-sky-500" />
                    U-Net Only: {fp.toFixed(2)} ha ({((fp / union) * 100).toFixed(1)}%)
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" />
                    GMW Only: {fn.toFixed(2)} ha ({((fn / union) * 100).toFixed(1)}%)
                  </span>
                </div>
              </div>
            );
          })()}

          {/* Uncalibrated Confidence Histogram */}
          {(() => {
            const bins = evaluation.confidence_analysis.overall_10m.histogram_10pct_bins;
            const entries = Object.entries(bins || {});
            if (entries.length === 0) return null;
            const maxVal = Math.max(1, ...entries.map(([, v]) => v));
            return (
              <div className="rounded-md border border-slate-800 bg-slate-950/50 p-3 text-xs">
                <div className="mb-2 flex items-center justify-between text-[11px]">
                  <span className="font-semibold text-slate-200">
                    Model Confidence Score Distribution (10 m Pixels, Uncalibrated)
                  </span>
                  <span className="text-slate-400 tabular-nums">
                    Mean {fmt(evaluation.confidence_analysis.overall_10m.mean_pct, 1)}% · Med{" "}
                    {fmt(evaluation.confidence_analysis.overall_10m.median_pct, 1)}%
                  </span>
                </div>
                <div className="grid h-20 grid-cols-10 items-end gap-1 pt-2">
                  {entries.map(([label, count]) => (
                    <div
                      key={label}
                      className="flex h-full flex-col items-center justify-end gap-1"
                      title={`${label}: ${count.toLocaleString()} pixels`}
                    >
                      <div
                        className="w-full rounded-t bg-gradient-to-t from-teal-700 to-emerald-400 transition-all"
                        style={{ height: `${Math.max(2, (count / maxVal) * 100)}%` }}
                      />
                      <span className="text-[9px] text-slate-500">{label.split("-")[0]}</span>
                    </div>
                  ))}
                </div>
              </div>
            );
          })()}

          {/* Confidence Threshold Sensitivity Sweep */}
          {evaluation.confidence_analysis.mangrove_threshold_sensitivity_30m.length > 0 && (
            <div className="overflow-x-auto rounded-md border border-slate-800 bg-slate-950/40">
              <table className="w-full text-left text-[11px] tabular-nums">
                <thead className="border-b border-slate-800 bg-slate-950/70 text-slate-400">
                  <tr>
                    <th className="px-3 py-1.5 font-medium">Conf. Threshold</th>
                    <th className="px-3 py-1.5 font-medium">Retained / Abstained (px)</th>
                    <th className="px-3 py-1.5 font-medium">IoU</th>
                    <th className="px-3 py-1.5 font-medium">Dice/F1</th>
                    <th className="px-3 py-1.5 font-medium">Precision</th>
                    <th className="px-3 py-1.5 font-medium">Recall</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 font-mono text-slate-300">
                  {evaluation.confidence_analysis.mangrove_threshold_sensitivity_30m.map((row) => (
                    <tr key={row.confidence_threshold_pct} className="hover:bg-slate-900/50">
                      <td className="px-3 py-1.5 text-slate-200">
                        ≥ {row.confidence_threshold_pct}%
                      </td>
                      <td className="px-3 py-1.5">
                        {row.retained_unet_mangrove_px} / {row.abstained_unet_mangrove_px}
                      </td>
                      <td className="px-3 py-1.5 text-emerald-300">{fmt(row.iou)}</td>
                      <td className="px-3 py-1.5">{fmt(row.dice_f1)}</td>
                      <td className="px-3 py-1.5">{fmt(row.precision)}</td>
                      <td className="px-3 py-1.5">{fmt(row.recall)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <p className="text-[11px] text-slate-400">
            <strong>Confidence score semantics:</strong>{" "}
            {evaluation.confidence_analysis.score_semantics} Disagreement clusters detected:{" "}
            {evaluation.spatial_disagreement.cluster_count}.
          </p>
        </div>
      )}

      {/* Stratified Sample Plan */}
      {samplingPlan && (
        <div className="mt-4 rounded-md border border-slate-800 bg-slate-950/40 p-3.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold text-slate-100">
              <MapPin className="h-3.5 w-3.5 text-sky-400" />
              <span>
                Proposed Field-Validation Sample Plan ({samplingPlan.total_samples}{" "}
                {samplingPlan.classification} points)
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <a
                href={api.getSamplePlanUrl(projectId, run.id, "geojson")}
                download
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-100 hover:bg-slate-700"
              >
                <Download className="h-3 w-3" /> GeoJSON
              </a>
              <a
                href={api.getSamplePlanUrl(projectId, run.id, "csv")}
                download
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-100 hover:bg-slate-700"
              >
                <Download className="h-3 w-3" /> CSV
              </a>
            </div>
          </div>
          <p className="mt-1 text-[11px] text-slate-400">
            Deterministic seed {samplingPlan.seed}, minimum spacing {samplingPlan.min_distance_m} m.
            Proposed survey targets only — NOT observed ground truth.
          </p>
          {Object.keys(samplingPlan.strata || {}).length > 0 && (
            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(samplingPlan.strata).map(([key, st]) => {
                const badgeColor =
                  st.priority === "CRITICAL"
                    ? "border-rose-700/70 bg-rose-950/60 text-rose-300"
                    : st.priority === "HIGH"
                      ? "border-amber-700/70 bg-amber-950/60 text-amber-300"
                      : "border-slate-700 bg-slate-900 text-slate-300";
                return (
                  <div
                    key={key}
                    className="rounded border border-slate-800 bg-slate-950/60 p-2.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-medium text-slate-200">{st.label}</span>
                      <span className={`rounded border px-1.5 py-0.5 font-mono text-[9px] ${badgeColor}`}>
                        {st.priority}
                      </span>
                    </div>
                    <div className="mt-1 flex justify-between text-slate-400 tabular-nums">
                      <span>
                        Target: <strong className="text-slate-100">{st.generated_count}</strong> /{" "}
                        {st.requested_count}
                      </span>
                      <span>Eligible: {st.eligible_pixels.toLocaleString()} px</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Field Reference Import, Creation, Review & Evaluation Foundation */}
      <div className="mt-4 rounded-md border border-slate-800 bg-slate-950/40 p-3.5 text-xs space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-semibold text-slate-100">
            Field-Reference Observations (FIELD_REFERENCE)
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {canImport && (
              <>
                <button
                  type="button"
                  onClick={() => setShowCreateForm((v) => !v)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-100 hover:bg-slate-700"
                >
                  <PlusCircle className="h-3 w-3" />
                  Add Observation
                </button>
                <select
                  aria-label="Field reference format"
                  value={importFormat}
                  onChange={(e) => setImportFormat(e.target.value as "csv" | "geojson")}
                  className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
                >
                  <option value="csv">CSV</option>
                  <option value="geojson">GeoJSON</option>
                </select>
                <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-teal-700 bg-teal-950/60 px-2.5 py-1 text-[11px] font-medium text-teal-200 hover:bg-teal-900/60">
                  <Upload className="h-3 w-3" />
                  {importing ? "Importing..." : "Import References"}
                  <input
                    type="file"
                    accept=".csv,.geojson,.json"
                    onChange={handleImport}
                    className="hidden"
                  />
                </label>
              </>
            )}
            <Button
              type="button"
              variant="secondary"
              disabled={evaluating}
              onClick={handleRunFieldEvaluation}
              className="px-2.5 py-1 text-[11px]"
            >
              {evaluating ? "Evaluating..." : "Evaluate Field Refs"}
            </Button>
          </div>
        </div>

        <p className="text-[11px] text-slate-400">
          {eligibility?.note ??
            "No field-reference observations imported. Formal local accuracy validation is unavailable."}
        </p>

        {/* Stratum filter for quick sample target inspection */}
        {sampleTargets.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="text-slate-400">Filter sample targets:</span>
            <select
              aria-label="Filter sample stratum"
              value={stratumFilter}
              onChange={(e) => setStratumFilter(e.target.value)}
              className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-200"
            >
              <option value="">All strata ({sampleTargets.length})</option>
              <option value="AGREEMENT_MANGROVE">Agreement Mangrove</option>
              <option value="UNET_MANGROVE_ONLY">U-Net Only</option>
              <option value="GMW_MANGROVE_ONLY">GMW Only</option>
              <option value="MANGROVE_BOUNDARY">Boundary</option>
              <option value="NON_MANGROVE_CONTROL">Control</option>
            </select>
            <span className="text-slate-500">
              Showing{" "}
              {stratumFilter
                ? sampleTargets.filter((s) => s.properties.sampling_stratum === stratumFilter).length
                : sampleTargets.length}{" "}
              SAMPLE_TARGET points on map
            </span>
          </div>
        )}

        {/* Manual observation creation form */}
        {showCreateForm && canImport && (
          <form
            onSubmit={handleCreateObservation}
            className="grid gap-2 rounded border border-slate-800 bg-slate-950/70 p-3 sm:grid-cols-3"
          >
            <Input
              placeholder="Observation ID (e.g. OBS-001)"
              value={obsForm.observation_id}
              onChange={(e) => setObsForm({ ...obsForm, observation_id: e.target.value })}
              required
            />
            <Input
              type="date"
              value={obsForm.observation_date}
              onChange={(e) => setObsForm({ ...obsForm, observation_date: e.target.value })}
              required
            />
            <Input
              placeholder="Observer / Source"
              value={obsForm.observer_or_source}
              onChange={(e) => setObsForm({ ...obsForm, observer_or_source: e.target.value })}
              required
            />
            <Input
              type="number"
              step="any"
              placeholder="Latitude (WGS84)"
              value={obsForm.latitude}
              onChange={(e) => setObsForm({ ...obsForm, latitude: e.target.value })}
              required
            />
            <Input
              type="number"
              step="any"
              placeholder="Longitude (WGS84)"
              value={obsForm.longitude}
              onChange={(e) => setObsForm({ ...obsForm, longitude: e.target.value })}
              required
            />
            <Input
              type="number"
              step="any"
              placeholder="Accuracy (m, optional)"
              value={obsForm.positional_accuracy_m}
              onChange={(e) => setObsForm({ ...obsForm, positional_accuracy_m: e.target.value })}
            />
            <select
              aria-label="Observed habitat class"
              value={obsForm.observed_habitat_class}
              onChange={(e) => setObsForm({ ...obsForm, observed_habitat_class: e.target.value })}
              className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-slate-200"
            >
              <option value="mangrove">mangrove</option>
              <option value="non_mangrove">non_mangrove</option>
              <option value="water">water</option>
              <option value="tidal_flat">tidal_flat</option>
              <option value="saltmarsh">saltmarsh</option>
              <option value="other_land">other_land</option>
              <option value="freshwater">freshwater</option>
            </select>
            <select
              aria-label="Observation method"
              value={obsForm.observation_method}
              onChange={(e) => setObsForm({ ...obsForm, observation_method: e.target.value })}
              className="rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-slate-200"
            >
              <option value="FIELD_VISIT">FIELD_VISIT</option>
              <option value="FIELD_VISIT_GROUND">FIELD_VISIT_GROUND</option>
              <option value="FIELD_VISIT_BOAT">FIELD_VISIT_BOAT</option>
              <option value="FIELD_VISIT_DRONE">FIELD_VISIT_DRONE</option>
              <option value="DESK_INTERPRETATION">DESK_INTERPRETATION</option>
            </select>
            <Input
              placeholder="Linked Sample ID (optional)"
              value={obsForm.sample_id}
              onChange={(e) => setObsForm({ ...obsForm, sample_id: e.target.value })}
            />
            <div className="sm:col-span-3 flex items-center justify-end gap-2">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setShowCreateForm(false)}
                className="px-2.5 py-1 text-xs"
              >
                Cancel
              </Button>
              <Button type="submit" disabled={creating} className="px-3 py-1 text-xs">
                {creating ? "Saving..." : "Save Observation (UNREVIEWED)"}
              </Button>
            </div>
          </form>
        )}

        {importError && <Alert variant="error">{importError}</Alert>}
        {reviewError && <Alert variant="error">{reviewError}</Alert>}
        {importSummary && (
          <Alert variant="info">
            Imported {importSummary.imported_count} record(s), rejected{" "}
            {importSummary.rejected_count}. {importSummary.validation_notice}
          </Alert>
        )}

        {/* Filter bar for observation records */}
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <select
            aria-label="Filter observation method"
            value={filterMethod}
            onChange={(e) => setFilterMethod(e.target.value)}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
          >
            <option value="">All methods</option>
            <option value="FIELD_VISIT">FIELD_VISIT</option>
            <option value="FIELD_VISIT_GROUND">FIELD_VISIT_GROUND</option>
            <option value="DESK_INTERPRETATION">DESK_INTERPRETATION</option>
          </select>
          <select
            aria-label="Filter review status"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
          >
            <option value="">All statuses</option>
            <option value="UNREVIEWED">UNREVIEWED</option>
            <option value="ACCEPTED">ACCEPTED</option>
            <option value="REJECTED">REJECTED</option>
            <option value="REVIEWED_ELIGIBLE">REVIEWED_ELIGIBLE</option>
          </select>
        </div>

        {references.length > 0 && (
          <div className="max-h-56 overflow-auto rounded border border-slate-800">
            <table className="w-full text-left text-[11px]">
              <thead className="border-b border-slate-800 bg-slate-900/80 text-slate-400">
                <tr>
                  <th className="px-2 py-1">ID</th>
                  <th className="px-2 py-1">Date</th>
                  <th className="px-2 py-1">Class</th>
                  <th className="px-2 py-1">Method</th>
                  <th className="px-2 py-1">Acc.</th>
                  <th className="px-2 py-1">Status</th>
                  {canReview && <th className="px-2 py-1">Review</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {references.map((r) => (
                  <tr key={r.id}>
                    <td className="px-2 py-1 font-mono">{r.observation_id}</td>
                    <td className="px-2 py-1">{r.observation_date}</td>
                    <td className="px-2 py-1">{r.observed_habitat_class}</td>
                    <td className="px-2 py-1">{r.observation_method}</td>
                    <td className="px-2 py-1 font-mono text-slate-400">
                      {r.positional_accuracy_m !== null ? `${r.positional_accuracy_m}m` : "unk."}
                    </td>
                    <td className="px-2 py-1 text-amber-300">{r.review_status}</td>
                    {canReview && (
                      <td className="px-2 py-1">
                        <div className="flex items-center gap-1">
                          <input
                            type="text"
                            placeholder="Note"
                            value={reviewNotes[r.id] || ""}
                            onChange={(e) =>
                              setReviewNotes({ ...reviewNotes, [r.id]: e.target.value })
                            }
                            className="w-20 rounded border border-slate-700 bg-slate-900 px-1 py-0.5 text-[10px]"
                          />
                          <button
                            type="button"
                            onClick={() => handleReview(r.id, "ACCEPTED")}
                            className="rounded border border-emerald-700 bg-emerald-950/60 px-1.5 py-0.5 text-[10px] text-emerald-300 hover:bg-emerald-900/60"
                          >
                            Accept
                          </button>
                          <button
                            type="button"
                            onClick={() => handleReview(r.id, "REJECTED")}
                            className="rounded border border-rose-700 bg-rose-950/60 px-1.5 py-0.5 text-[10px] text-rose-300 hover:bg-rose-900/60"
                          >
                            Reject
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Field-Reference Evaluation Results (Strictly separated from GMW) */}
        {fieldEval && (
          <div className="rounded border border-slate-800 bg-slate-950/70 p-3 text-[11px] space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-slate-100">
                Field-Reference Evaluation Result
              </span>
              <span className="font-mono text-amber-300">{fieldEval.status}</span>
            </div>
            <p className="text-slate-400">{fieldEval.note}</p>
            <div className="flex flex-wrap gap-4 font-mono text-slate-300">
              <span>Field Visits Eligible: {fieldEval.eligible_field_visit_count}</span>
              <span>Desk Interp. Eligible: {fieldEval.eligible_desk_interpretation_count}</span>
              <span>Excluded: {fieldEval.excluded_count}</span>
            </div>
            {fieldEval.field_visit_confusion_matrix && (
              <div className="mt-1 font-mono text-emerald-300">
                Field Visit Binary: TP={fieldEval.field_visit_confusion_matrix.true_positive} FP=
                {fieldEval.field_visit_confusion_matrix.false_positive} FN=
                {fieldEval.field_visit_confusion_matrix.false_negative} TN=
                {fieldEval.field_visit_confusion_matrix.true_negative} | IoU=
                {fmt(fieldEval.field_visit_confusion_matrix.iou)} | F1=
                {fmt(fieldEval.field_visit_confusion_matrix.dice_f1)}
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
