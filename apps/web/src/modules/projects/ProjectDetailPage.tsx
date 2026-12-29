import { ArrowLeft, Trash2, UserPlus } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ProjectMap } from "../../components/ProjectMap";
import {
  Alert,
  Button,
  Card,
  Input,
  LoadingState,
  RoleBadge,
  Select,
  StatusBadge,
} from "../../components/ui/Primitives";
import { api, ApiError } from "../../services/api";
import type {
  BoundaryHistoryResponse,
  Project,
  ProjectBoundary,
  ProjectMember,
  ProjectRole,
  ProjectUpdatePayload,
} from "../../types/api";
import { ProjectForm } from "./ProjectForm";
import { ProjectGeographySection } from "./ProjectGeographySection";

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [currentBoundary, setCurrentBoundary] = useState<ProjectBoundary | null>(null);
  const [selectedBoundary, setSelectedBoundary] = useState<ProjectBoundary | null>(null);
  const [boundaryHistory, setBoundaryHistory] = useState<BoundaryHistoryResponse | null>(null);
  const [boundaryLoading, setBoundaryLoading] = useState(true);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [memberError, setMemberError] = useState<string | null>(null);
  const [memberSuccess, setMemberSuccess] = useState<string | null>(null);
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<ProjectRole>("FIELD_RESEARCHER");
  const [addingMember, setAddingMember] = useState(false);

  const loadBoundaryState = useCallback(async (id: string) => {
    setBoundaryLoading(true);
    try {
      const historyRes = await api.getBoundaryHistory(id);
      setBoundaryHistory(historyRes);
      if (historyRes.current_version !== null) {
        const latest = await api.getCurrentBoundary(id);
        setCurrentBoundary(latest);
        setSelectedBoundary(latest);
      } else {
        setCurrentBoundary(null);
        setSelectedBoundary(null);
      }
    } catch {
      setCurrentBoundary(null);
      setSelectedBoundary(null);
      setBoundaryHistory(null);
    } finally {
      setBoundaryLoading(false);
    }
  }, []);

  const loadData = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const [projData, memberData] = await Promise.all([
        api.getProject(projectId),
        api.listMembers(projectId),
      ]);
      setProject(projData);
      setMembers(memberData);
      await loadBoundaryState(projectId);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to load project details.");
    } finally {
      setLoading(false);
    }
  }, [projectId, loadBoundaryState]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const canManage = project?.my_role === "OWNER" || project?.my_role === "ADMIN";
  const isAdmin = project?.my_role === "ADMIN";

  async function handleUpdate(payload: ProjectUpdatePayload) {
    if (!projectId) return;
    const updated = await api.updateProject(projectId, payload);
    setProject(updated);
    setEditing(false);
  }

  async function handleArchive() {
    if (!projectId) return;
    setError(null);
    try {
      const updated = await api.updateProject(projectId, { status: "ARCHIVED" });
      setProject(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to archive project.");
    }
  }

  async function handleAddMember(event: FormEvent) {
    event.preventDefault();
    if (!projectId) return;
    setMemberError(null);
    setMemberSuccess(null);

    if (!memberEmail.trim().includes("@")) {
      setMemberError("Enter a valid user email address.");
      return;
    }

    setAddingMember(true);
    try {
      const added = await api.addMember(projectId, {
        email: memberEmail.trim(),
        role: memberRole,
      });
      setMembers((prev) => [...prev, added]);
      setMemberEmail("");
      setMemberSuccess(`Added ${added.full_name} (${added.role}).`);
    } catch (err) {
      setMemberError(err instanceof ApiError ? err.message : "Unable to add member.");
    } finally {
      setAddingMember(false);
    }
  }

  async function handleRemoveMember(userId: string) {
    if (!projectId) return;
    setMemberError(null);
    setMemberSuccess(null);
    try {
      await api.removeMember(projectId, userId);
      setMembers((prev) => prev.filter((m) => m.user_id !== userId));
    } catch (err) {
      setMemberError(err instanceof ApiError ? err.message : "Unable to remove member.");
    }
  }

  async function handleSelectBoundaryVersion(version: number) {
    if (!projectId) return;
    const versionBoundary = await api.getBoundaryVersion(projectId, version);
    setSelectedBoundary(versionBoundary);
  }

  async function handleBoundaryUploaded(boundary: ProjectBoundary) {
    if (!projectId) return;
    setCurrentBoundary(boundary);
    setSelectedBoundary(boundary);
    const historyRes = await api.getBoundaryHistory(projectId);
    setBoundaryHistory(historyRes);
  }

  if (loading) {
    return <LoadingState label="Loading project..." />;
  }

  if (error && !project) {
    return (
      <div className="space-y-4">
        <Link to="/projects" className="inline-flex items-center gap-1.5 text-sm text-teal-400">
          <ArrowLeft className="h-4 w-4" /> Back to projects
        </Link>
        <Alert variant="error">{error}</Alert>
      </div>
    );
  }

  if (!project) return null;

  const activeBoundary = selectedBoundary ?? currentBoundary;

  return (
    <div className="space-y-8">
      {/* Editorial Site Hero (no boxed generic card) */}
      <section className="relative border-b border-[#50D6BB]/18 pb-6 pt-1">
        <div className="mb-4 flex flex-wrap items-center gap-2 text-xs text-[#687F80]">
          <Link to="/projects" className="font-medium text-[#50D6BB] transition-colors hover:text-[#7ee6d0]">
            Projects
          </Link>
          <span aria-hidden="true">/</span>
          <span className="truncate text-[#99AFAD]">{project.name}</span>
        </div>

        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="min-w-0 max-w-3xl space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded border border-[#50D6BB]/30 bg-[#50D6BB]/10 px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-[#50D6BB]">
                {project.ecosystem}
              </span>
              <StatusBadge status={project.status} />
              <RoleBadge role={project.my_role} />
              {activeBoundary && (
                <span className="rounded border border-[#A8D58B]/30 bg-[#A8D58B]/10 px-2 py-0.5 font-mono text-[10px] text-[#A8D58B]">
                  Boundary v{activeBoundary.version} · {activeBoundary.crs}
                </span>
              )}
            </div>

            <h1 className="font-display text-4xl font-normal tracking-tight text-[#EDF7F4] sm:text-5xl">
              {project.site_name ? project.site_name : project.name}
            </h1>

            <p className="text-sm font-medium tracking-wide text-[#50D6BB]">
              {project.name}
              {[project.district, project.state, project.country_code].filter(Boolean).length > 0 &&
                ` — ${[project.district, project.state, project.country_code].filter(Boolean).join(", ")}`}
            </p>

            {project.description && (
              <p className="max-w-2xl text-sm leading-relaxed text-[#99AFAD]">
                {project.description}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={`/projects/${project.id}/ecowatch`}
              className="inline-flex items-center justify-center rounded-md bg-[#50D6BB] px-4 py-2 text-sm font-semibold text-[#07151A] transition-colors hover:bg-[#6ae0c8] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#50D6BB]"
            >
              Open EcoWatch
            </Link>
            {canManage && (
              <>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setEditing((prev) => !prev)}
                >
                  {editing ? "Cancel edit" : "Edit metadata"}
                </Button>
                {project.status !== "ARCHIVED" && (
                  <Button type="button" variant="danger" onClick={handleArchive}>
                    Archive project
                  </Button>
                )}
              </>
            )}
          </div>
        </div>

        {/* Hairline Metadata Bar */}
        <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-1.5 font-mono text-[11px] text-[#99AFAD]">
          <span>ID {project.id.slice(0, 8)}</span>
          <span>
            Ref.{" "}
            {project.latitude !== null && project.longitude !== null
              ? `${project.latitude.toFixed(4)}° N, ${project.longitude.toFixed(4)}° E`
              : "Not recorded"}
          </span>
          <span className="text-[#E7B85B]">
            Provisional research AOI — not an official legal forest boundary
          </span>
        </div>
      </section>

      {/* Connected Geographic Profile Strip (replaces 5 disconnected cards) */}
      <section aria-label="Geographic profile" className="border-y border-[#50D6BB]/15 bg-[#0A1D23]/65">
        <dl className="grid grid-cols-2 divide-y divide-[#50D6BB]/10 sm:grid-cols-3 lg:grid-cols-6 lg:divide-x lg:divide-y-0">
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Study area (AOI)</dt>
            <dd className="tabular-nums mt-0.5 text-lg font-semibold text-[#EDF7F4]">
              {activeBoundary
                ? `${activeBoundary.calculated_area_ha.toLocaleString(undefined, { maximumFractionDigits: 2 })} ha`
                : "—"}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">
              {activeBoundary ? "Geometric polygon only" : "No boundary"}
            </dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Perimeter</dt>
            <dd className="tabular-nums mt-0.5 text-lg font-semibold text-[#EDF7F4]">
              {activeBoundary ? `${(activeBoundary.perimeter_m / 1000).toFixed(2)} km` : "—"}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">WGS84 geodesic</dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Boundary version</dt>
            <dd className="font-mono mt-0.5 text-lg font-semibold text-[#50D6BB]">
              {activeBoundary ? `v${activeBoundary.version}` : "None"}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">
              {activeBoundary ? activeBoundary.geometry_type : "Awaiting upload"}
            </dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">CRS</dt>
            <dd className="font-mono mt-0.5 text-lg font-semibold text-[#EDF7F4]">
              {activeBoundary ? activeBoundary.crs : "EPSG:4326"}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">RFC 7946</dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Ecosystem</dt>
            <dd className="mt-0.5 text-lg font-semibold text-[#A8D58B]">{project.ecosystem}</dd>
            <dd className="text-[10px] text-[#99AFAD]">Coastal blue-carbon</dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Lifecycle status</dt>
            <dd className="mt-0.5 text-lg font-semibold text-[#EDF7F4]">{project.status}</dd>
            <dd className="text-[10px] text-[#99AFAD]">Administrative only</dd>
          </div>
        </dl>
      </section>

      {/* Contextual Workspace Tabs */}
      <nav aria-label="Project sections" className="flex flex-wrap items-center gap-1 border-b border-[#50D6BB]/15 text-xs">
        <a
          href="#geography"
          className="border-b-2 border-[#50D6BB] px-3.5 py-2 font-medium text-[#EDF7F4] transition-colors hover:text-[#50D6BB]"
        >
          Project Geography
        </a>
        <Link
          to={`/projects/${project.id}/ecowatch`}
          className="border-b-2 border-transparent px-3.5 py-2 font-medium text-[#99AFAD] transition-colors hover:border-[#50D6BB]/40 hover:text-[#EDF7F4]"
        >
          EcoWatch
        </Link>
        <Link
          to={`/projects/${project.id}/ecowatch?tab=model`}
          className="border-b-2 border-transparent px-3.5 py-2 font-medium text-[#99AFAD] transition-colors hover:border-[#50D6BB]/40 hover:text-[#EDF7F4]"
        >
          Model Assessment
        </Link>
        <Link
          to={`/projects/${project.id}/ecowatch?tab=fieldtrace`}
          className="border-b-2 border-transparent px-3.5 py-2 font-medium text-[#99AFAD] transition-colors hover:border-[#50D6BB]/40 hover:text-[#EDF7F4]"
        >
          FieldTrace
        </Link>
      </nav>

      {error && <Alert variant="error">{error}</Alert>}

      {editing && canManage && (
        <Card className="p-5">
          <h2 className="mb-4 text-base font-semibold text-[#EDF7F4]">Edit Project Metadata</h2>
          <ProjectForm
            initial={project}
            submitLabel="Save changes"
            onSubmit={(payload) => handleUpdate(payload as ProjectUpdatePayload)}
            onCancel={() => setEditing(false)}
          />
        </Card>
      )}

      {/* Dominant Geospatial Workspace (~67% Map + ~33% Geographic Intelligence Rail) */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <ProjectMap
            projects={[project]}
            boundaries={
              activeBoundary
                ? [
                    {
                      projectId: project.id,
                      projectName: project.name,
                      boundary: activeBoundary,
                    },
                  ]
                : []
            }
            heightClassName="h-[460px] lg:h-[560px]"
          />
        </div>

        <aside className="flex flex-col justify-between border-l border-[#50D6BB]/15 bg-[#0A1D23]/55 p-5 lg:col-span-4">
          <div className="space-y-4">
            <h2 className="border-b border-[#50D6BB]/15 pb-2.5 text-xs font-semibold uppercase tracking-wider text-[#50D6BB]">
              Geographic Intelligence
            </h2>
            <dl className="divide-y divide-[#50D6BB]/10 text-xs">
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Site location</dt>
                <dd className="text-right font-medium text-[#EDF7F4]">
                  {[project.site_name, project.district, project.state]
                    .filter(Boolean)
                    .join(", ") || "Not supplied"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Reference coords</dt>
                <dd className="font-mono tabular-nums text-right text-[#EDF7F4]">
                  {project.latitude !== null && project.longitude !== null
                    ? `${project.latitude.toFixed(4)}° N, ${project.longitude.toFixed(4)}° E`
                    : "Not supplied"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Validation status</dt>
                <dd
                  className={`text-right font-medium ${
                    activeBoundary ? "text-[#A8D58B]" : "text-[#E7B85B]"
                  }`}
                >
                  {activeBoundary ? "Valid Geometry (Shapely)" : "Awaiting Boundary"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Geometry / CRS</dt>
                <dd className="font-mono text-right text-[#EDF7F4]">
                  {activeBoundary ? `${activeBoundary.geometry_type} · ${activeBoundary.crs}` : "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Geodesic area</dt>
                <dd className="tabular-nums text-right text-[#EDF7F4]">
                  {activeBoundary
                    ? `${activeBoundary.calculated_area_ha.toLocaleString(undefined, { maximumFractionDigits: 2 })} ha`
                    : "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Perimeter</dt>
                <dd className="tabular-nums text-right text-[#EDF7F4]">
                  {activeBoundary
                    ? `${activeBoundary.perimeter_m.toLocaleString(undefined, { maximumFractionDigits: 1 })} m`
                    : "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Declared area</dt>
                <dd className="tabular-nums text-right text-[#EDF7F4]">
                  {project.area_ha !== null
                    ? `${project.area_ha.toLocaleString()} ha`
                    : "Not supplied"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Upload source</dt>
                <dd className="font-mono text-right text-[#99AFAD]">
                  {activeBoundary ? activeBoundary.source : "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-3 py-2.5">
                <dt className="text-[#687F80]">Uploaded (UTC)</dt>
                <dd className="text-right text-[#99AFAD]">
                  {activeBoundary ? new Date(activeBoundary.created_at).toLocaleDateString() : "—"}
                </dd>
              </div>
            </dl>
          </div>

          <div className="mt-5 space-y-2 border-t border-[#50D6BB]/15 pt-3.5 text-[11px] leading-relaxed text-[#99AFAD]">
            <p>
              <strong className="text-[#EDF7F4]">Basemaps:</strong> Sentinel-2 cloudless annual
              mosaic (EOX, CC BY-NC-SA 4.0) for spatial context only — distinct from analysis-time
              monitoring rasters. Toggle to Topo (SRTM/OpenTopoMap) or Streets (OpenStreetMap).
            </p>
            <p className="text-[#687F80]">
              Geometric AOI area is not measured mangrove extent or restored area.
            </p>
          </div>
        </aside>
      </div>

      <div id="geography" className="scroll-mt-20">
        <ProjectGeographySection
          projectId={project.id}
          declaredAreaHa={project.area_ha}
          canManage={canManage}
          currentBoundary={currentBoundary}
          selectedBoundary={selectedBoundary}
          history={boundaryHistory}
          loading={boundaryLoading}
          onSelectVersion={handleSelectBoundaryVersion}
          onBoundaryUploaded={handleBoundaryUploaded}
        />
      </div>

      <Card className="p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-100">Project Access & Members</h2>
            <p className="text-xs text-slate-400">
              Server-enforced project roles (`OWNER`, `FIELD_RESEARCHER`, `REVIEWER`).
            </p>
          </div>
          {!canManage && (
            <span className="text-xs text-slate-400">
              Read-only access ({project.my_role})
            </span>
          )}
        </div>

        {memberError && (
          <div className="mb-3">
            <Alert variant="error">{memberError}</Alert>
          </div>
        )}
        {memberSuccess && (
          <div className="mb-3">
            <Alert variant="success">{memberSuccess}</Alert>
          </div>
        )}

        {canManage && (
          <form onSubmit={handleAddMember} className="mb-5 flex flex-wrap gap-3" noValidate>
            <div className="min-w-[220px] flex-1">
              <Input
                type="email"
                aria-label="Member email"
                value={memberEmail}
                onChange={(e) => setMemberEmail(e.target.value)}
                placeholder="registered-user@organization.org"
              />
            </div>
            <div className="w-48">
              <Select
                aria-label="Member role"
                value={memberRole}
                onChange={(e) => setMemberRole(e.target.value as ProjectRole)}
              >
                <option value="FIELD_RESEARCHER">FIELD_RESEARCHER</option>
                <option value="REVIEWER">REVIEWER</option>
                {isAdmin && <option value="OWNER">OWNER</option>}
              </Select>
            </div>
            <Button type="submit" disabled={addingMember}>
              <UserPlus className="h-4 w-4" />
              {addingMember ? "Adding..." : "Add member"}
            </Button>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-4 font-medium">Name</th>
                <th className="py-2 pr-4 font-medium">Email</th>
                <th className="py-2 pr-4 font-medium">Project Role</th>
                {canManage && <th className="py-2 text-right font-medium">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {members.map((m) => (
                <tr key={m.user_id}>
                  <td className="py-2.5 pr-4 text-slate-100">{m.full_name}</td>
                  <td className="py-2.5 pr-4 text-slate-300">{m.email}</td>
                  <td className="py-2.5 pr-4">
                    <RoleBadge role={m.role} />
                  </td>
                  {canManage && (
                    <td className="py-2.5 text-right">
                      <Button
                        type="button"
                        variant="ghost"
                        aria-label={`Remove ${m.full_name}`}
                        onClick={() => handleRemoveMember(m.user_id)}
                      >
                        <Trash2 className="h-4 w-4 text-rose-400" />
                      </Button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
