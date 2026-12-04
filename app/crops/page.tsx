import Link from "next/link";

import { Badge, PageHeader, Panel, SourceLine } from "@/components/ui/kit";
import { formatNumber } from "@/lib/format";
import {
  countyProduction,
  cropDistributionCaveat,
  cropEvidenceGaps,
  cropProfiles,
  productionSource,
} from "@/lib/crops";

export const dynamic = "force-dynamic";

export default function CropsPage() {
  return (
    <div className="mx-auto max-w-[1100px]">
      <PageHeader
        eyebrow="Crop climate reference · Nyeri County"
        title="What each crop needs, and what NCI still does not know"
        intro="Requirements, critical growth stages and known risks for crops reported in Nyeri County, drawn from county reports and national crop guides. This is a reference for a conversation with an extension officer — not a ward suitability map, planting calendar or crop-specific forecast."
        badges={<><Badge tone="info">Sourced requirements</Badge><Badge tone="muted">No ward crop map</Badge><Badge tone="muted">No crop advice</Badge></>}
      />

      <section className="mt-8 grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Panel title="Read this before using a crop profile" note="The most important limitation is geographic.">
          <p className="text-[13px] leading-relaxed text-ink">
            {cropDistributionCaveat}
          </p>
          <ul className="mt-3 space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· A county total does not show which ward produces a crop.</li>
            <li>· A county seed or seedling programme is not a distribution map.</li>
            <li>· A crop requirement is not evidence that the crop will thrive on a particular farm.</li>
            <li>· A temperature or rainfall threshold is not a local stress warning.</li>
          </ul>
        </Panel>
        <Panel title="Why no crop-specific forecast advice" note="Every missing input needed before naming a crop.">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· No ward crop area, variety or planting-date register.</li>
            <li>· No farm soil test or root-zone moisture measurement.</li>
            <li>· No validated local pest and disease observation feed.</li>
            <li>· No calibrated crop yield or stress model for Nyeri.</li>
            <li>· No seasonal forecast or official agricultural advisory integrated.</li>
          </ul>
          <SourceLine>For a crop decision, use the crop guide, your own field records and a county extension officer.</SourceLine>
        </Panel>
      </section>

      <section className="mt-5">
        <Panel title="County-reported production, 2023/24" note="This is a county aggregate from the Nyeri County Annual Progress Report. It is not a ward breakdown and not a current-season estimate.">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-rule font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">
                  <th scope="col" className="px-2 py-2">Crop</th>
                  <th scope="col" className="px-2 py-2 text-right">Reported production</th>
                  <th scope="col" className="px-2 py-2">What this does not tell you</th>
                </tr>
              </thead>
              <tbody>
                {countyProduction.map((row) => (
                  <tr key={row.crop} className="border-b border-rule/60 last:border-0">
                    <th scope="row" className="px-2 py-1.5 font-medium text-ink">{row.crop}</th>
                    <td className="px-2 py-1.5 text-right font-mono text-ink">{formatNumber(row.millionKg, 1)} million kg</td>
                    <td className="px-2 py-1.5 text-[11.5px] text-ink-soft">Ward area, variety, yield per farm and current condition</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <SourceLine>
            Source: <a className="text-brand underline underline-offset-2" href={productionSource.url} rel="noreferrer">{productionSource.label}</a>. {" "}
            {productionSource.note}
          </SourceLine>
        </Panel>
      </section>

      <section aria-label="Crop profiles" className="mt-8 space-y-3">
        {cropProfiles.map((crop) => (
          <details key={crop.id} className="card group p-0" open={crop.id === "coffee"}>
            <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-3 px-5 py-4 list-none [&::-webkit-details-marker]:hidden">
              <div className="flex flex-wrap items-baseline gap-2">
                <h2 className="text-[16px] font-medium text-ink">{crop.name}</h2>
                <span className="font-mono text-[9.5px] uppercase tracking-[0.08em] text-ink-faint">{crop.type}</span>
              </div>
              <span className="font-mono text-[9.5px] uppercase tracking-[0.08em] text-brand">Open profile +</span>
            </summary>
            <div className="border-t border-rule px-5 pb-5 pt-4">
              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <p className="data-label">Distribution evidence</p>
                  <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{crop.distribution}</p>
                </div>
                <div>
                  <p className="data-label">Planting and season</p>
                  <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{crop.calendar}</p>
                </div>
                <div>
                  <p className="data-label">Water requirement</p>
                  <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{crop.water}</p>
                </div>
                <div>
                  <p className="data-label">Temperature</p>
                  <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{crop.temperature}</p>
                </div>
                <div>
                  <p className="data-label">Soil</p>
                  <p className="mt-1 text-[12px] leading-relaxed text-ink-soft">{crop.soil}</p>
                </div>
                <div>
                  <p className="data-label">Critical stages</p>
                  <ul className="mt-1 space-y-1 text-[12px] leading-relaxed text-ink-soft">
                    {crop.criticalStages.map((stage) => <li key={stage}>· {stage}</li>)}
                  </ul>
                </div>
              </div>

              {crop.horticulture ? (
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full min-w-[560px] border-collapse text-left text-[11.5px]">
                    <thead>
                      <tr className="border-b border-rule font-mono text-[9px] uppercase tracking-[0.08em] text-ink-faint">
                        <th scope="col" className="px-2 py-1.5">Vegetable</th>
                        <th scope="col" className="px-2 py-1.5">Indicative seasonal water</th>
                        <th scope="col" className="px-2 py-1.5">Critical stage</th>
                        <th scope="col" className="px-2 py-1.5">Note</th>
                      </tr>
                    </thead>
                    <tbody>
                      {crop.horticulture.map((row) => (
                        <tr key={row.crop} className="border-b border-rule/60 last:border-0">
                          <th scope="row" className="px-2 py-1.5 font-medium text-ink">{row.crop}</th>
                          <td className="px-2 py-1.5 font-mono text-ink-soft">{row.water}</td>
                          <td className="px-2 py-1.5 text-ink-soft">{row.criticalStage}</td>
                          <td className="px-2 py-1.5 text-ink-soft">{row.note}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}

              <div className="mt-4 border-t border-rule pt-3">
                <p className="data-label">Known risks to confirm locally</p>
                <ul className="mt-1 space-y-1 text-[12px] leading-relaxed text-ink-soft">
                  {crop.risks.map((risk) => <li key={risk}>· {risk}</li>)}
                </ul>
              </div>

              <div className="mt-4 flex flex-wrap items-baseline gap-x-4 gap-y-1 border-t border-rule pt-3">
                <span className="font-mono text-[9px] uppercase tracking-[0.08em] text-ink-faint">Sources</span>
                {crop.sources.map((source) => (
                  <a key={source.url} href={source.url} rel="noreferrer" className="text-[11px] text-brand underline underline-offset-2">
                    {source.label}
                  </a>
                ))}
              </div>
            </div>
          </details>
        ))}
      </section>

      <section className="mt-8 grid gap-5 md:grid-cols-2">
        <Panel title="What would make ward crop intelligence possible" note="In dependency order.">
          <ol className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            {cropEvidenceGaps.map((gap, index) => (
              <li key={gap} className="border-l-2 border-rule pl-3">{index + 1}. {gap}</li>
            ))}
          </ol>
        </Panel>
        <Panel title="Use the right service for the question" note="NCI can support a conversation; it cannot replace the people accountable for a farm decision.">
          <ul className="space-y-2 text-[12px] leading-relaxed text-ink-soft">
            <li>· <span className="text-ink">This week&apos;s rain and field conditions:</span> <Link href="/agriculture" className="text-brand underline underline-offset-2">Farmer climate service</Link>.</li>
            <li>· <span className="text-ink">Monthly and seasonal rainfall:</span> <Link href="/rainfall" className="text-brand underline underline-offset-2">Rainfall workspace</Link>.</li>
            <li>· <span className="text-ink">Drought evidence:</span> <Link href="/drought" className="text-brand underline underline-offset-2">Drought monitoring</Link>.</li>
            <li>· <span className="text-ink">Planting, variety, pest and input decisions:</span> county agricultural extension officer and the relevant crop guide.</li>
            <li>· <span className="text-ink">Official weather warnings:</span> Kenya Meteorological Department.</li>
          </ul>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link href="/agriculture" className="btn btn-primary">Farmer climate service</Link>
            <Link href="/reports/agricultural-bulletin" className="btn">Agricultural bulletin</Link>
          </div>
        </Panel>
      </section>
    </div>
  );
}