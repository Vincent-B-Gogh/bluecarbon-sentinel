import { Download, History, Layers, Upload } from "lucide-react";
import { useRef, useState, type ChangeEvent } from "react";
import { Alert, Button, Card } from "../../components/ui/Primitives";
import { api, ApiError } from "../../services/api";
import type { BoundaryHistoryResponse, ProjectBoundary } from "../../types/api";

const MAX_CLIENT_FILE_BYTES = 2 * 1024 * 1024;

interface ProjectGeographySectionProps {
  projectId: string;
  declaredAreaHa: number | null;
  canManage: boolean;
  currentBoundary: ProjectBoundary | null;
  selectedBoundary: ProjectBoundary | null;
  history: BoundaryHistoryResponse | null;
  loading: boolean;
  onSelectVersion: (version: number) => Promise<void>;
  onBoundaryUploaded: (boundary: ProjectBoundary) => Promise<void>;
}

export function ProjectGeographySection({
  projectId,
  declaredAreaHa,
  canManage,
  currentBoundary,
  selectedBoundary,
  history,
  loading,
  onSelectVersion,
  onBoundaryUploaded,
}: ProjectGeographySectionProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploading, setUploading] = useState(false);
  const [selectedFileName, setSelectedFileName] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [switchingVersion, setSwitchingVersion] = useState(false);

  async function handleFileSelected(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setSelectedFileName(file.name);
    setUploadError(null);
    setUploadSuccess(null);

    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".geojson") && !lower.endsWith(".json")) {
      setUploadError("Select a .geojson or .json file.");
      return;
    }

    if (file.size === 0) {
      setUploadError("The selected file is empty.");
      return;
    }

    if (file.size > MAX_CLIENT_FILE_BYTES) {
      setUploadError("File exceeds the 2 MB upload limit.");
      return;
    }

    setUploading(true);
    try {
      const created = await api.uploadBoundary(projectId, file);
      await onBoundaryUploaded(created);
      setUploadSuccess(
        `Uploaded boundary version v${created.version} (${created.calculated_area_ha.toLocaleString()} ha geometric area).`
      );
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : "Failed to upload boundary GeoJSON.");
    } finally {
      setUploading(false);
    }
  }

  async function handleVersionClick(version: number) {
    setSwitchingVersion(true);
    setUploadError(null);
    try {
      await onSelectVersion(version);
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : "Unable to load boundary version.");
    } finally {
      setSwitchingVersion(false);
    }
  }

  const displayed = selectedBoundary ?? currentBoundary;
  const isViewingHistorical =
    Boolean(displayed && currentBoundary && displayed.version !== currentBoundary.version);

  return (
    <Card className="p-5">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-teal-400" />
            <h2 className="text-base font-semibold text-slate-100">Project Geography</h2>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Versioned RFC 7946 GeoJSON boundary (`EPSG:4326`) with WGS84 geodesic measurement.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {displayed && (
            <a
              href={api.getBoundaryDownloadUrl(projectId, displayed.version)}
              download={`project-${projectId}-v${displayed.version}.geojson`}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-100 transition-colors hover:bg-slate-700"
            >
              <Download className="h-3.5 w-3.5" />
              Download GeoJSON (v{displayed.version})
            </a>
          )}

          {canManage && (
            <>
              <input
                ref={fileInputRef}
                type="file"
                accept=".geojson,.json,application/geo+json,application/json"
                aria-label="Upload GeoJSON boundary file"
                className="hidden"
                onChange={handleFileSelected}
              />
              <Button
                type="button"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
              >
                <Upload className="h-4 w-4" />
                {uploading
                  ? "Validating & measuring..."
                  : currentBoundary
                    ? "Upload new version"
                    : "Upload GeoJSON boundary"}
              </Button>
            </>
          )}
        </div>
      </div>

      {selectedFileName && (
        <div className="mb-3 text-xs text-slate-400">
          Selected file: <span className="font-mono text-slate-200">{selectedFileName}</span>
          {uploading ? " · Uploading & validating..." : ""}
        </div>
      )}
      {uploadError && (
        <div className="mb-4">
          <Alert variant="error">{uploadError}</Alert>
        </div>
      )}
      {uploadSuccess && (
        <div className="mb-4">
          <Alert variant="success">{uploadSuccess}</Alert>
        </div>
      )}

      {loading ? (
        <div className="py-4 text-sm text-slate-400">Loading boundary metadata...</div>
      ) : !displayed ? (
        <div className="rounded-md border border-dashed border-slate-700 bg-slate-950/50 p-6 text-center">
          <p className="text-sm font-medium text-slate-200">
            No project boundary uploaded yet
          </p>
          <p className="mx-auto mt-1 max-w-lg text-xs text-slate-400">
            {canManage
              ? "Select a .geojson or .json Polygon, MultiPolygon, or Feature (EPSG:4326, max 2 MB). For the Ansure Creek pilot, browse to data/fixtures/ansure_creek_provisional_aoi.geojson in the repository folder."
              : "A project owner or administrator can upload a GeoJSON boundary for this site."}
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {isViewingHistorical && currentBoundary && (
            <Alert variant="info">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  Inspecting historical boundary <strong>v{displayed.version}</strong> (read-only).
                  Current boundary is <strong>v{currentBoundary.version}</strong>.
                </span>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={switchingVersion}
                  onClick={() => handleVersionClick(currentBoundary.version)}
                >
                  Return to current (v{currentBoundary.version})
                </Button>
              </div>
            </Alert>
          )}

          <dl className="grid gap-4 rounded-md border border-slate-800 bg-slate-950/60 p-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-xs text-slate-400">Boundary Version</dt>
              <dd className="mt-1 font-medium text-slate-100">
                v{displayed.version}{" "}
                <span className="ml-1 rounded bg-teal-950 px-1.5 py-0.5 text-[11px] text-teal-300">
                  {isViewingHistorical ? "Historical" : "Current"}
                </span>
              </dd>
            </div>

            <div>
              <dt className="text-xs text-slate-400">Geometry Type / CRS</dt>
              <dd className="mt-1 font-medium text-slate-100">
                {displayed.geometry_type} · {displayed.crs}
              </dd>
            </div>

            <div>
              <dt className="text-xs text-slate-400">Calculated Geometric Area</dt>
              <dd className="tabular-nums mt-1 font-semibold text-teal-300">
                {displayed.calculated_area_ha.toLocaleString(undefined, {
                  maximumFractionDigits: 2,
                })}{" "}
                ha
              </dd>
              <p className="mt-0.5 text-[11px] text-slate-400">
                Geometric boundary only — not observed mangrove cover or restored area
              </p>
            </div>

            <div>
              <dt className="text-xs text-slate-400">Boundary Perimeter</dt>
              <dd className="tabular-nums mt-1 font-medium text-slate-100">
                {displayed.perimeter_m.toLocaleString(undefined, { maximumFractionDigits: 1 })} m (
                {(displayed.perimeter_m / 1000).toFixed(2)} km)
              </dd>
            </div>

            <div>
              <dt className="text-xs text-slate-400">Upload Date (UTC)</dt>
              <dd className="mt-1 text-slate-200">
                {new Date(displayed.created_at).toLocaleString()}
              </dd>
            </div>

            <div>
              <dt className="text-xs text-slate-400">Upload Source</dt>
              <dd className="mt-1 text-slate-200">{displayed.source}</dd>
            </div>

            <div className="sm:col-span-2">
              <dt className="text-xs text-slate-400">Measurement Method & Declared Comparison</dt>
              <dd className="mt-1 text-xs text-slate-300">
                {displayed.measurement_method}
                {declaredAreaHa !== null
                  ? ` · Declared project area remains separate (${declaredAreaHa.toLocaleString()} ha).`
                  : " · No declared area recorded."}
              </dd>
            </div>
          </dl>

          {history && history.items.length > 0 && (
            <div>
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <History className="h-3.5 w-3.5 text-teal-400" />
                Boundary Version History ({history.items.length})
              </div>
              <div className="overflow-x-auto rounded-md border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                    <tr>
                      <th className="px-3 py-2 font-medium">Version</th>
                      <th className="px-3 py-2 font-medium">Type</th>
                      <th className="px-3 py-2 font-medium">Geometric Area</th>
                      <th className="px-3 py-2 font-medium">Perimeter</th>
                      <th className="px-3 py-2 font-medium">Uploaded</th>
                      <th className="px-3 py-2 font-medium">Source</th>
                      <th className="px-3 py-2 text-right font-medium">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {history.items.map((item) => {
                      const selected = displayed.version === item.version;
                      return (
                        <tr
                          key={item.id}
                          className={selected ? "bg-teal-950/30" : "hover:bg-slate-800/30"}
                        >
                          <td className="px-3 py-2 font-medium text-slate-100">
                            v{item.version}
                            {item.is_current && (
                              <span className="ml-1.5 rounded bg-emerald-950 px-1.5 py-0.5 text-[10px] text-emerald-300">
                                Current
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-slate-300">{item.geometry_type}</td>
                          <td className="tabular-nums px-3 py-2 text-slate-200">
                            {item.calculated_area_ha.toLocaleString(undefined, {
                              maximumFractionDigits: 2,
                            })}{" "}
                            ha
                          </td>
                          <td className="tabular-nums px-3 py-2 text-slate-300">
                            {item.perimeter_m.toLocaleString(undefined, {
                              maximumFractionDigits: 1,
                            })}{" "}
                            m
                          </td>
                          <td className="px-3 py-2 text-slate-400">
                            {new Date(item.created_at).toLocaleString()}
                          </td>
                          <td className="px-3 py-2 text-slate-400">{item.source}</td>
                          <td className="px-3 py-2 text-right">
                            <Button
                              type="button"
                              variant={selected ? "secondary" : "ghost"}
                              disabled={switchingVersion || selected}
                              onClick={() => handleVersionClick(item.version)}
                            >
                              {selected ? "Viewing" : "Inspect"}
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
