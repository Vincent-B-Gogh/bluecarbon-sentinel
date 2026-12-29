import {
  Activity,
  ArrowRight,
  Compass,
  FolderKanban,
  Layers,
  Plus,
  Satellite,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ProjectMap } from "../../components/ProjectMap";
import {
  Alert,
  Button,
  EmptyState,
  RoleBadge,
  StatusBadge,
} from "../../components/ui/Primitives";
import { api, ApiError } from "../../services/api";
import type { MonitoringRunSummary, Project } from "../../types/api";

interface RecentRunItem extends MonitoringRunSummary {
  project_name: string;
}

export function OverviewPage() {
  const navigate = useNavigate();
  const [projects, setProjects] = useState<Project[]>([]);
  const [recentRuns, setRecentRuns] = useState<RecentRunItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await api.listProjects({ limit: 100, offset: 0 });
        if (!active) return;
        setProjects(res.items);
        setTotal(res.total);

        const targets = res.items.slice(0, 5);
        const runResults = await Promise.allSettled(
          targets.map(async (p) => {
            const list = await api.listMonitoringRuns(p.id);
            return list.slice(0, 3).map((r) => ({ ...r, project_name: p.name }));
          })
        );
        if (!active) return;
        const collected: RecentRunItem[] = [];
        for (const r of runResults) {
          if (r.status === "fulfilled") collected.push(...r.value);
        }
        collected.sort((a, b) => b.created_at.localeCompare(a.created_at));
        setRecentRuns(collected.slice(0, 8));
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "Failed to load project overview.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  const activeCount = projects.filter((p) => p.status === "ACTIVE").length;
  const draftCount = projects.filter((p) => p.status === "DRAFT").length;
  const archivedCount = projects.filter((p) => p.status === "ARCHIVED").length;
  const completedRunsCount = recentRuns.filter((r) => r.status === "COMPLETED").length;

  return (
    <div className="space-y-8">
      {/* Editorial Command Header */}
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[#50D6BB]/18 pb-5">
        <div className="max-w-2xl space-y-1.5">
          <div className="font-mono text-[10px] font-medium uppercase tracking-widest text-[#50D6BB]">
            Ocean Observatory · Command Centre
          </div>
          <h1 className="font-display text-3xl font-normal tracking-tight text-[#EDF7F4] sm:text-4xl">
            Environmental Intelligence Overview
          </h1>
          <p className="text-sm text-[#99AFAD]">
            Live operational posture across registered coastal monitoring projects, satellite runs,
            and evidence readiness — derived strictly from persisted backend records.
          </p>
        </div>

        <Link to="/projects?new=1">
          <Button type="button">
            <Plus className="h-4 w-4" />
            New mangrove project
          </Button>
        </Link>
      </header>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Connected Status Strip (replaces 4 generic cards) */}
      <section aria-label="Workspace telemetry" className="border-y border-[#50D6BB]/15 bg-[#0A1D23]/65">
        <dl className="grid grid-cols-2 divide-y divide-[#50D6BB]/10 sm:grid-cols-3 lg:grid-cols-5 lg:divide-x lg:divide-y-0">
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Accessible projects</dt>
            <dd className="tabular-nums mt-0.5 text-2xl font-semibold text-[#EDF7F4]">
              {loading ? "—" : total}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">Server-enforced RBAC</dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Active</dt>
            <dd className="tabular-nums mt-0.5 text-2xl font-semibold text-[#A8D58B]">
              {loading ? "—" : activeCount}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">Lifecycle status</dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Draft</dt>
            <dd className="tabular-nums mt-0.5 text-2xl font-semibold text-[#E7B85B]">
              {loading ? "—" : draftCount}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">Setup or awaiting run</dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Archived</dt>
            <dd className="tabular-nums mt-0.5 text-2xl font-semibold text-[#99AFAD]">
              {loading ? "—" : archivedCount}
            </dd>
            <dd className="text-[10px] text-[#687F80]">Read-only records</dd>
          </div>
          <div className="px-4 py-3.5">
            <dt className="text-[11px] text-[#687F80]">Completed runs</dt>
            <dd className="tabular-nums mt-0.5 text-2xl font-semibold text-[#50D6BB]">
              {loading ? "—" : completedRunsCount}
            </dd>
            <dd className="text-[10px] text-[#99AFAD]">Across recent 5 projects</dd>
          </div>
        </dl>
      </section>

      {!loading && total === 0 && !error ? (
        <EmptyState
          icon={<Satellite className="h-8 w-8 text-[#50D6BB]" />}
          title="Register your first project"
          description="No mangrove projects are assigned to your account yet. Create a project record with its site coordinates, upload a GeoJSON boundary, and launch EcoWatch Sentinel-2 monitoring."
          action={
            <Link to="/projects?new=1">
              <Button type="button">Create first mangrove project</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Dominant Coastal Context Map */}
          <div className="lg:col-span-7">
            <ProjectMap
              projects={projects}
              heightClassName="h-[420px]"
              onSelectProject={(id) => navigate(`/projects/${id}`)}
            />
          </div>

          {/* Structured Project Activity Rail */}
          <aside className="flex flex-col border-l border-[#50D6BB]/15 bg-[#0A1D23]/55 p-5 lg:col-span-5">
            <div className="mb-3 flex items-center justify-between border-b border-[#50D6BB]/15 pb-2.5">
              <h2 className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#50D6BB]">
                <FolderKanban className="h-3.5 w-3.5" />
                Project Activity
              </h2>
              <Link
                to="/projects"
                className="inline-flex items-center gap-1 text-xs font-medium text-[#50D6BB] hover:underline"
              >
                All projects <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            <div className="divide-y divide-[#50D6BB]/10">
              {projects.slice(0, 6).map((project) => (
                <Link
                  key={project.id}
                  to={`/projects/${project.id}`}
                  className="group block py-3 transition-colors hover:bg-[#10252C]/60"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-sm font-medium text-[#EDF7F4] group-hover:text-[#50D6BB]">
                      {project.name}
                    </span>
                    <StatusBadge status={project.status} />
                  </div>
                  <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-[#99AFAD]">
                    <span className="inline-flex items-center gap-1.5">
                      <Compass className="h-3 w-3 text-[#687F80]" />
                      {[project.site_name, project.state, project.country_code]
                        .filter(Boolean)
                        .join(", ")}
                    </span>
                    <RoleBadge role={project.my_role} />
                  </div>
                </Link>
              ))}
            </div>
          </aside>
        </div>
      )}

      {/* Observation & Monitoring Intelligence Section */}
      <section className="grid gap-6 border-t border-[#50D6BB]/15 pt-6 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#50D6BB]">
              <Activity className="h-3.5 w-3.5" />
              Monitoring & Observation Runs
            </h2>
            <span className="font-mono text-[10px] text-[#687F80]">
              {recentRuns.length} recent record{recentRuns.length === 1 ? "" : "s"}
            </span>
          </div>

          {recentRuns.length > 0 ? (
            <div className="overflow-x-auto rounded-lg border border-[#50D6BB]/15 bg-[#0A1D23]/60">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#50D6BB]/15 bg-[#10252C]/70 text-[11px] uppercase tracking-wider text-[#687F80]">
                  <tr>
                    <th className="px-3.5 py-2.5 font-medium">Project</th>
                    <th className="px-3.5 py-2.5 font-medium">Observation Pair</th>
                    <th className="px-3.5 py-2.5 font-medium">Status</th>
                    <th className="px-3.5 py-2.5 font-medium">Model</th>
                    <th className="px-3.5 py-2.5 font-medium">AOI</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#50D6BB]/10 text-[#EDF7F4]">
                  {recentRuns.map((run) => (
                    <tr key={run.id} className="hover:bg-[#10252C]/50">
                      <td className="px-3.5 py-2.5">
                        <Link
                          to={`/projects/${run.project_id}/ecowatch`}
                          className="font-medium text-[#50D6BB] hover:underline"
                        >
                          {run.project_name}
                        </Link>
                      </td>
                      <td className="px-3.5 py-2.5 font-mono text-[11px] text-[#99AFAD]">
                        {run.t1_acquired_at?.slice(0, 10) || run.t1_item_id} →{" "}
                        {run.t2_acquired_at?.slice(0, 10) || run.t2_item_id}
                      </td>
                      <td className="px-3.5 py-2.5">
                        <span
                          className={
                            run.status === "COMPLETED"
                              ? "text-[#A8D58B]"
                              : run.status === "FAILED"
                                ? "text-[#E06C75]"
                                : "text-[#E7B85B]"
                          }
                        >
                          {run.status}
                        </span>
                      </td>
                      <td className="px-3.5 py-2.5 font-mono text-[11px] text-[#99AFAD]">
                        {run.model_status}
                      </td>
                      <td className="px-3.5 py-2.5 font-mono text-[#99AFAD]">
                        v{run.boundary_version}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-[#50D6BB]/25 bg-[#0A1D23]/45 p-6">
              <div className="text-xs font-semibold uppercase tracking-wider text-[#EDF7F4]">
                No monitoring runs executed yet
              </div>
              <p className="mt-1.5 max-w-xl text-xs leading-relaxed text-[#99AFAD]">
                Select a project with an uploaded GeoJSON boundary and open{" "}
                <strong className="text-[#EDF7F4]">EcoWatch</strong> to discover Sentinel-2 L2A
                observations, compute NDVI/NDMI, compare against Global Mangrove Watch v4.1.12, and
                generate SHA-256 evidence manifests.
              </p>
            </div>
          )}
        </div>

        {/* Evidence Readiness & Scope Panel */}
        <aside className="space-y-4 lg:col-span-4">
          <div className="border-b border-[#50D6BB]/15 pb-2.5">
            <h2 className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#50D6BB]">
              <Layers className="h-3.5 w-3.5" />
              Evidence & Platform Scope
            </h2>
          </div>
          <ul className="space-y-2.5 text-xs text-[#99AFAD]">
            <li className="flex items-start gap-2">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#50D6BB]" />
              <span>
                <strong className="text-[#EDF7F4]">Provenance classes:</strong> Every output
                distinguishes OBSERVED, DERIVED, MODEL_DERIVED, and REFERENCE_PRODUCT.
              </span>
            </li>
            <li className="flex items-start gap-2">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#A8D58B]" />
              <span>
                <strong className="text-[#EDF7F4]">Scientific foundation:</strong> Inherited
                BlueCarbon-AI U-Net model is isolated and explicitly credited as exploratory
                inference.
              </span>
            </li>
            <li className="flex items-start gap-2">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#E7B85B]" />
              <span>
                <strong className="text-[#EDF7F4]">Scope integrity:</strong> Does not issue
                certified carbon credits or claim accredited independent verification.
              </span>
            </li>
          </ul>
        </aside>
      </section>
    </div>
  );
}
