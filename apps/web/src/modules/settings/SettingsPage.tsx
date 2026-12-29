import { useAuth } from "../../app/AuthContext";
import { Card, RoleBadge } from "../../components/ui/Primitives";

export function SettingsPage() {
  const { user } = useAuth();

  return (
    <div className="space-y-7">
      <header className="space-y-1.5 border-b border-[#50D6BB]/18 pb-5">
        <div className="font-mono text-[10px] font-medium uppercase tracking-widest text-[#50D6BB]">
          Account & Governance
        </div>
        <h1 className="font-display text-3xl font-normal tracking-tight text-[#EDF7F4] sm:text-4xl">
          Account & Settings
        </h1>
        <p className="text-sm text-[#99AFAD]">
          Authenticated session identity and platform provenance attribution.
        </p>
      </header>

      {user && (
        <Card className="p-5">
          <h2 className="mb-4 border-b border-[#50D6BB]/15 pb-2.5 text-xs font-semibold uppercase tracking-wider text-[#50D6BB]">
            Account Profile
          </h2>
          <dl className="grid gap-4 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-[#687F80]">Full name</dt>
              <dd className="mt-0.5 font-medium text-[#EDF7F4]">{user.full_name}</dd>
            </div>
            <div>
              <dt className="text-xs text-[#687F80]">Email address</dt>
              <dd className="mt-0.5 font-mono text-xs text-[#EDF7F4]">{user.email}</dd>
            </div>
            <div>
              <dt className="text-xs text-[#687F80]">System role</dt>
              <dd className="mt-1">
                <RoleBadge role={user.system_role} />
              </dd>
            </div>
            <div>
              <dt className="text-xs text-[#687F80]">Session storage</dt>
              <dd className="mt-0.5 text-xs text-[#99AFAD]">
                HttpOnly server-validated cookie session
              </dd>
            </div>
          </dl>
        </Card>
      )}

      <Card className="p-5 text-sm text-[#99AFAD]">
        <h2 className="mb-2 text-base font-semibold text-[#EDF7F4]">About BlueCarbon Sentinel</h2>
        <p className="text-[#EDF7F4]">
          <strong>BlueCarbon Sentinel</strong> (v0.1.0) — Created by Vincent.
        </p>
        <p className="mt-2 text-xs leading-relaxed text-[#99AFAD]">
          Measure environmental change. Explain how measurements were obtained. Preserve their
          provenance. Make evidence independently verifiable.
        </p>
        <p className="mt-3 border-t border-[#50D6BB]/15 pt-3 text-xs text-[#687F80]">
          Scientific foundation selectively incorporates MIT-licensed modules originally created by
          Yanick Sanchez (BlueCarbon-AI). See{" "}
          <code className="text-[#99AFAD]">THIRD_PARTY_NOTICES.md</code> and{" "}
          <code className="text-[#99AFAD]">LICENSE</code> in the repository for dataset and
          software attributions.
        </p>
      </Card>
    </div>
  );
}
