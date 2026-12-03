import Link from "next/link";

import { release } from "@/lib/platform-status";

export function SiteFooter() {
  return (
    <footer className="border-t border-rule bg-wash/60">
      <div className="mx-auto max-w-[1180px] px-5 py-12 md:px-8">
        <div className="grid gap-10 md:grid-cols-[1.4fr_1fr_1fr]">
          <div>
            <p className="font-mono text-[12px] tracking-[0.22em] text-deep">NCI</p>
            <p className="mt-3 max-w-sm text-[13.5px] leading-relaxed text-ink-soft">
              Nyeri Climate Intelligence is a climate intelligence and environmental monitoring platform
              developed and operated by OmniTrust Africa.
            </p>
          </div>

          <div>
            <p className="data-label">Status</p>
            <p className="mt-3 text-[13px] leading-relaxed text-ink-soft">
              {release.label}, {release.stage}
              <br />
              Release v{release.version} · {release.date}
            </p>
          </div>

          <div>
            <p className="data-label">Documentation</p>
            <p className="mt-3 font-mono text-[11.5px] leading-relaxed text-ink-soft">
              <Link href="/methodology" className="underline underline-offset-2">
                Methodology and limitations
              </Link>
              <br />
              docs/PROJECT_OVERVIEW.md
              <br />
              docs/SYSTEM_ARCHITECTURE.md
              <br />
              docs/DATA_STRATEGY.md
            </p>
          </div>
        </div>

        <div className="mt-10 space-y-2 border-t border-rule pt-6 text-[12px] leading-relaxed text-ink-faint">
          <p>
            NCI is not an official Kenya Meteorological Department product and does not issue official
            weather warnings or forecasts.
          </p>
          <p>
            NCI is not owned, operated or endorsed by the County Government of Nyeri. Any future
            collaboration will be stated explicitly.
          </p>
          <p>© {new Date().getFullYear()} OmniTrust Africa.</p>
        </div>
      </div>
    </footer>
  );
}
