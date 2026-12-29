import {
  Cpu,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Satellite,
  Settings,
  ShieldCheck,
  Target,
  X,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useMatch, useNavigate } from "react-router-dom";
import { useAuth } from "../app/AuthContext";
import { Button, RoleBadge } from "./ui/Primitives";

const PRIMARY_NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/projects", label: "Projects", icon: FolderKanban, end: false },
  { to: "/settings", label: "Settings", icon: Settings, end: true },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  const projectMatch = useMatch("/projects/:projectId/*");
  const activeProjectId = projectMatch?.params.projectId;
  const activeTab = new URLSearchParams(location.search).get("tab") || "all";

  useEffect(() => {
    if (!mobileOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMobileOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const projectNavItems = activeProjectId
    ? [
        {
          to: `/projects/${activeProjectId}`,
          label: "Project Overview",
          icon: FolderKanban,
          isActive: location.pathname === `/projects/${activeProjectId}` && location.hash !== "#geography",
        },
        {
          to: `/projects/${activeProjectId}#geography`,
          label: "Project Geography",
          icon: MapPin,
          isActive: location.pathname === `/projects/${activeProjectId}` && location.hash === "#geography",
        },
        {
          to: `/projects/${activeProjectId}/ecowatch`,
          label: "EcoWatch",
          icon: Satellite,
          isActive:
            location.pathname === `/projects/${activeProjectId}/ecowatch` &&
            (activeTab === "all" || activeTab === "observations" || activeTab === "indices" || activeTab === "reference" || activeTab === "evidence"),
        },
        {
          to: `/projects/${activeProjectId}/ecowatch?tab=model`,
          label: "Model Assessment",
          icon: Cpu,
          isActive:
            location.pathname === `/projects/${activeProjectId}/ecowatch` && activeTab === "model",
        },
        {
          to: `/projects/${activeProjectId}/ecowatch?tab=fieldtrace`,
          label: "FieldTrace",
          icon: Target,
          isActive:
            location.pathname === `/projects/${activeProjectId}/ecowatch` &&
            activeTab === "fieldtrace",
        },
      ]
    : [];

  const navContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div className="space-y-6">
        <Link
          to="/"
          onClick={() => setMobileOpen(false)}
          className="flex items-center gap-2.5 border-b border-slate-800/90 pb-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-400"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#50D6BB]/12 text-[#50D6BB] ring-1 ring-[#50D6BB]/30">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-wider text-[#EDF7F4]">
              BLUECARBON SENTINEL
            </div>
            <div className="text-[11px] text-[#687F80]">Coastal Intelligence</div>
          </div>
        </Link>

        <div>
          <div className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Workspace
          </div>
          <nav aria-label="Main navigation" className="space-y-1">
            {PRIMARY_NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-400 ${
                    isActive
                      ? "bg-teal-950/90 text-teal-200 ring-1 ring-teal-800/70"
                      : "text-slate-300 hover:bg-slate-800/75 hover:text-white"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
        </div>

        {projectNavItems.length > 0 && (
          <div className="border-t border-slate-800/80 pt-4">
            <div className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              Active Project
            </div>
            <nav aria-label="Project navigation" className="space-y-1">
              {projectNavItems.map(({ to, label, icon: Icon, isActive }) => (
                <Link
                  key={to}
                  to={to}
                  onClick={() => setMobileOpen(false)}
                  className={`flex items-center gap-2.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-400 ${
                    isActive
                      ? "bg-slate-800/90 text-teal-200 ring-1 ring-slate-700"
                      : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" />
                  <span>{label}</span>
                </Link>
              ))}
            </nav>
          </div>
        )}
      </div>

      <div className="border-t border-slate-800/90 pt-4 text-xs text-slate-500">
        <p className="font-medium text-slate-400">BlueCarbon Sentinel v0.1.0</p>
        <p className="mt-0.5">Created by Vincent</p>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#07151A] text-[#EDF7F4]">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-[#50D6BB]/15 bg-[#0A1D23] lg:block">
        <div className="sticky top-0 h-screen overflow-y-auto">{navContent}</div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-black/65"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 border-r border-[#50D6BB]/20 bg-[#0A1D23]">
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
            {navContent}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#50D6BB]/15 bg-[#0A1D23]/92 px-4 backdrop-blur lg:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="truncate text-xs font-medium uppercase tracking-wider text-slate-400">
              {activeProjectId ? "Project MRV Workspace" : "Coastal Blue-Carbon MRV Platform"}
            </span>
          </div>

          <div className="flex items-center gap-2.5 sm:gap-3">
            {user && (
              <Link
                to="/settings"
                className="flex items-center gap-2.5 rounded-md px-2 py-1 text-sm transition-colors hover:bg-slate-800/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-400"
              >
                <div className="hidden text-right sm:block">
                  <div className="text-xs font-medium text-slate-200">{user.full_name}</div>
                  <div className="text-[11px] text-slate-400">{user.email}</div>
                </div>
                <RoleBadge role={user.system_role} />
              </Link>
            )}
            <Button variant="ghost" type="button" onClick={handleLogout} aria-label="Sign out">
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Sign out</span>
            </Button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
