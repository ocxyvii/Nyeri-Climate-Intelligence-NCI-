import Link from "next/link";

import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { acquisition, analytics, geography, processing, release, risk } from "@/lib/platform-status";

export const metadata = { title: "About NCI" };

const STEPS = [
  ["Acquire", "Download a source product with its licence and checksum, and register the dataset version."],
  ["Validate", "Check units, time zone, duplicates, missing values and physical bounds before anything is derived."],
  ["Process", "Harmonise to a canonical variable dictionary and store an analysis-ready product with a manifest."],
  ["Analyse", "Compute indicators on the command line against a declared baseline, with confidence and completeness."],
  ["Assess", "Evaluate hazards separately from exposure and vulnerability; refuse a risk class when either is missing."],
  ["Serve", "Read stored results through a bounded API. The browser never computes a climate value."],
] as const;

export default function AboutPage() {
  const contact = process.env.NEXT_PUBLIC_NCI_CONTACT_EMAIL;

  return (
    <div className="mx-auto max-w-[980px]">
      <PageHeader
        eyebrow="About NCI"
        title="What this platform is, and what it refuses to claim"
        intro="Nyeri Climate Intelligence is a climate intelligence and environmental monitoring platform for Nyeri County, Kenya. It turns meteorological, reanalysis and geospatial data into traceable information for residents, farmers, researchers and county institutions — and states the limits of that information on the same screen."
        badges={<><Badge tone="muted">{release.stage} · v{release.version}</Badge><Badge tone="info">OmniTrust Africa</Badge></>}
      />

      <section className="mt-8 grid gap-5 md:grid-cols-2">
        <Panel title="Purpose">
          <div className="space-y-3 text-[13px] leading-relaxed text-ink-soft">
            <p>
              NCI exists to make county climate evidence inspectable: what the record shows, how it was
              produced, how spatially precise it is, and where it stops being useful. It is a decision-support
              platform, not an official forecasting or warning service.
            </p>
            <p>
              It serves the public with plain-language conditions and provenance; farmers with seasonal
              rainfall and dry-spell context; county officers with comparisons, coverage and trend evidence;
              and researchers with definitions, methods and exportable results.
            </p>
          </div>
        </Panel>
        <Panel title="Authority and endorsement">
          <ul className="space-y-2.5 text-[12.5px] leading-relaxed text-ink-soft">
            <li>· NCI is developed and operated by <span className="text-ink">OmniTrust Africa</span>.</li>
            <li>· It is not an official Kenya Meteorological Department product.</li>
            <li>· It is not endorsed by the County Government of Nyeri or any agency.</li>
            <li>· No formal data-sharing agreement, partnership or government ownership exists.</li>
            <li>· Official warnings remain the authority of the issuing institution and are never edited by NCI.</li>
          </ul>
        </Panel>
      </section>

      <section className="mt-5">
        <Panel title="How a value reaches this screen" note="Six steps, each with a stored artefact.">
          <ol className="grid gap-3 text-[12px] leading-relaxed text-ink-soft md:grid-cols-3">
            {STEPS.map(([step, detail], index) => (
              <li key={step} className="border-t border-rule pt-2">
                <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink">{index + 1}. {step}</p>
                <p className="mt-1">{detail}</p>
              </li>
            ))}
          </ol>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 md:grid-cols-2">
        <Panel title="Data sources" note="Actual acquisition state, not a wish list.">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li><span className="text-ink">NASA POWER daily</span> — reanalysis point extraction, 1991–2025, acquired.</li>
            <li><span className="text-ink">Copernicus DEM GLO-30</span> — 30.92 m window, acquired.</li>
            <li><span className="text-ink">geoBoundaries KEN ADM1–ADM3</span> — 2026-11-02 edition, validated.</li>
            <li><span className="text-ink">SoilGrids 2.0</span> — soil properties, acquired.</li>
            <li><span className="text-ink">Sentinel-1/2</span> — scene inventories only.</li>
            <li><span className="text-ink">NOAA GFS 0.25°</span> — one analysis cycle, four fields.</li>
            <li><span className="text-ink">Not acquired</span> — CHIRPS, ERA5-Land, GPM IMERG, MODIS, WorldCover, KMD records.</li>
          </ul>
          <SourceLine>{acquisition.datasets} datasets · {acquisition.files} files · {acquisition.checksPassed} checks passed · {acquisition.checksFailed} failed.</SourceLine>
        </Panel>

        <Panel title="Quality and uncertainty" note="How both are represented.">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· Every indicator carries a completeness percentage and a quality status.</li>
            <li>· Confidence is <span className="text-ink">limited</span> wherever one coarse grid cell and one reanalysis source are involved.</li>
            <li>· Prediction intervals are empirical and labelled as not calibrated.</li>
            <li>· Missing values are stored as null and shown as gaps; nothing is filled with zero or a regional mean.</li>
            <li>· Six monitoring points resolve to two daily series, so cross-site differences are not independent observations.</li>
            <li>· No model is approved for operational use.</li>
          </ul>
        </Panel>
      </section>

      <section className="mt-5 grid gap-5 md:grid-cols-[1.1fr_1fr]">
        <Panel title="What is not available" note="The reason each gap exists, stated rather than hidden.">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· Live station weather — no KMD feed or agreement.</li>
            <li>· Exposure and vulnerability — no population or socioeconomic dataset.</li>
            <li>· Flood assessment — no hydrology, flood inventory or hydraulic model.</li>
            <li>· Vegetation and soil moisture — no pixels or ERA5-Land.</li>
            <li>· Crop-specific advice — no crop calendar or crop distribution.</li>
            <li>· Projections — CMIP6 and CORDEX not acquired.</li>
            <li>· Role-based institutional access — authentication not configured in this deployment.</li>
          </ul>
          <div className="mt-3 flex flex-wrap gap-3">
            <Link href="/data" className="btn">Full data register</Link>
            <Link href="/warnings" className="btn">Warning authority</Link>
          </div>
        </Panel>

        <Panel title="Contact and feedback" note="Only configured channels are shown.">
          {contact ? (
            <p className="text-[13px] text-ink-soft">
              Report an inaccurate value or a broken view to{" "}
              <a className="text-brand underline underline-offset-2" href={`mailto:${contact}`}>{contact}</a>. Include
              the page, monitoring point and period so it can be traced to a stored result.
            </p>
          ) : (
            <p className="text-[13px] leading-relaxed text-ink-soft">
              No contact address is configured for this deployment. Set{" "}
              <span className="font-mono text-[11px]">NEXT_PUBLIC_NCI_CONTACT_EMAIL</span> to publish a verified
              channel; a placeholder address is deliberately not shown.
            </p>
          )}
          <SourceLine>
            Report issues with the chart period, unit, source and page so the underlying run can be located.
            Do not send personal or sensitive data.
          </SourceLine>
          <p className="mt-3 text-[11px] leading-relaxed text-ink-faint">
            Release {release.version} · {release.stage} · {release.date}. Engine {analytics.engineVersion}; risk
            engine {risk.engineVersion}; {geography.wards} wards; {processing.powerSites} monitoring points.
          </p>
        </Panel>
      </section>

      <section className="mt-5">
        <Panel title="Methodology library" note="Every screen links back to a written method.">
          <ul className="grid gap-2 text-[12px] md:grid-cols-2">
            {[
              ["Climate analytics architecture", "CLIMATE_ANALYTICS_ARCHITECTURE.md"],
              ["Indicator registry", "CLIMATE_INDICATOR_REGISTRY.md"],
              ["Baselines and anomalies", "CLIMATE_BASELINES_AND_ANOMALIES.md"],
              ["Drought risk methodology", "DROUGHT_RISK_METHODOLOGY.md"],
              ["Exposure and vulnerability", "EXPOSURE_AND_VULNERABILITY_METHODS.md"],
              ["Predictive modelling", "PREDICTIVE_MODELLING_ARCHITECTURE.md"],
              ["Early-warning governance", "EARLY_WARNING_GOVERNANCE.md"],
              ["Model governance", "MODEL_GOVERNANCE.md"],
            ].map(([label, file]) => (
              <li key={file} className="flex items-baseline justify-between gap-2 border-b border-rule/60 py-1.5">
                <span className="text-ink-soft">{label}</span>
                <span className="font-mono text-[10px] text-ink-faint">docs/{file}</span>
              </li>
            ))}
          </ul>
        </Panel>
      </section>
    </div>
  );
}
