import { ArrowRight, Compass, Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ProjectMap } from "../../components/ProjectMap";
import {
  Alert,
  Button,
  Card,
  EmptyState,
  RoleBadge,
  Select,
  StatusBadge,
} from "../../components/ui/Primitives";
import { api, ApiError } from "../../services/api";
import type { Project, ProjectCreatePayload, ProjectStatus } from "../../types/api";
import { ProjectForm } from "./ProjectForm";

const PAGE_SIZE = 10;

export function ProjectsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [showCreate, setShowCreate] = useState(searchParams.get("new") === "1");
  const [statusFilter, setStatusFilter] = useState<ProjectStatus | "">("");
  const [offset, setOffset] = useState(0);
  const [projects, setProjects] = useState<Project[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listProjects({
        status: statusFilter || undefined,
        limit: PAGE_SIZE,
        offset,
      });
      setProjects(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load projects.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, offset]);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  async function handleCreate(payload: ProjectCreatePayload) {
    await api.createProject(payload);
    setShowCreate(false);
    setSearchParams({});
    setOffset(0);
    await loadProjects();
  }

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[#50D6BB]/18 pb-5">
        <div className="space-y-1.5">
          <div className="font-mono text-[10px] font-medium uppercase tracking-widest text-[#50D6BB]">
            Geospatial Catalogue
          </div>
          <h1 className="font-display text-3xl font-normal tracking-tight text-[#EDF7F4] sm:text-4xl">
            Mangrove Monitoring Projects
          </h1>
          <p className="text-sm text-[#99AFAD]">
            Manage coastal MRV study sites, reference coordinates, boundaries, and project roles.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Select
            aria-label="Filter projects by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as ProjectStatus | "");
              setOffset(0);
            }}
            className="w-40"
          >
            <option value="">All statuses</option>
            <option value="DRAFT">DRAFT</option>
            <option value="ACTIVE">ACTIVE</option>
            <option value="ARCHIVED">ARCHIVED</option>
          </Select>

          <Button type="button" onClick={() => setShowCreate((prev) => !prev)}>
            <Plus className="h-4 w-4" />
            {showCreate ? "Close form" : "New project"}
          </Button>
        </div>
      </header>

      {error && <Alert variant="error">{error}</Alert>}

      {showCreate && (
        <Card className="p-5">
          <h2 className="mb-4 text-base font-semibold text-[#EDF7F4]">
            Register Mangrove Project
          </h2>
          <ProjectForm
            onSubmit={(payload) => handleCreate(payload as ProjectCreatePayload)}
            onCancel={() => {
              setShowCreate(false);
              setSearchParams({});
            }}
          />
        </Card>
      )}

      {!loading && projects.length === 0 ? (
        <EmptyState
          title="No projects found"
          description={
            statusFilter
              ? `No projects match status ${statusFilter}.`
              : "Create your first mangrove project to get started."
          }
        />
      ) : (
        <>
          <ProjectMap projects={projects} heightClassName="h-72" />

          <div className="overflow-hidden rounded-lg border border-[#50D6BB]/15 bg-[#0A1D23]/65">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#50D6BB]/15 bg-[#10252C]/75 text-[11px] uppercase tracking-wider text-[#687F80]">
                  <tr>
                    <th className="px-4 py-3 font-medium">Project</th>
                    <th className="px-4 py-3 font-medium">Location</th>
                    <th className="px-4 py-3 font-medium">Coords (WGS84)</th>
                    <th className="px-4 py-3 font-medium">Declared Area</th>
                    <th className="px-4 py-3 font-medium">Role</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="px-4 py-3 text-right font-medium">Open</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#50D6BB]/10">
                  {projects.map((p) => (
                    <tr key={p.id} className="transition-colors hover:bg-[#10252C]/55">
                      <td className="px-4 py-3.5">
                        <Link
                          to={`/projects/${p.id}`}
                          className="font-medium text-[#EDF7F4] transition-colors hover:text-[#50D6BB]"
                        >
                          {p.name}
                        </Link>
                        {p.site_name && (
                          <div className="mt-0.5 text-xs text-[#99AFAD]">{p.site_name}</div>
                        )}
                      </td>
                      <td className="px-4 py-3.5 text-xs text-[#99AFAD]">
                        <span className="inline-flex items-center gap-1.5">
                          <Compass className="h-3.5 w-3.5 text-[#687F80]" />
                          {[p.district, p.state, p.country_code].filter(Boolean).join(", ")}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 font-mono text-xs tabular-nums text-[#99AFAD]">
                        {p.latitude !== null && p.longitude !== null
                          ? `${p.latitude.toFixed(4)}, ${p.longitude.toFixed(4)}`
                          : "—"}
                      </td>
                      <td className="tabular-nums px-4 py-3.5 text-xs text-[#EDF7F4]">
                        {p.area_ha !== null ? `${p.area_ha.toLocaleString()} ha` : "Not supplied"}
                      </td>
                      <td className="px-4 py-3.5">
                        <RoleBadge role={p.my_role} />
                      </td>
                      <td className="px-4 py-3.5">
                        <StatusBadge status={p.status} />
                      </td>
                      <td className="px-4 py-3.5 text-right">
                        <Link
                          to={`/projects/${p.id}`}
                          className="inline-flex items-center gap-1 text-xs font-medium text-[#50D6BB] hover:underline"
                        >
                          Workspace <ArrowRight className="h-3 w-3" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {total > PAGE_SIZE && (
              <div className="flex items-center justify-between border-t border-[#50D6BB]/15 px-4 py-3 text-xs text-[#99AFAD]">
                <span>
                  Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
                </span>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  >
                    Previous
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={offset + PAGE_SIZE >= total}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
