import Link from "next/link";

export type Tone = "ok" | "warn" | "stop" | "muted" | "info";

const TONES: Record<Tone, string> = {
  ok: "border-positive/35 bg-positive/10 text-positive",
  warn: "border-warning/35 bg-warning/10 text-warning",
  stop: "border-danger/35 bg-danger/10 text-danger",
  info: "border-water/35 bg-water/10 text-water",
  muted: "border-rule bg-paper text-ink-soft",
};

export function Badge({ tone = "muted", children }: { tone?: Tone; children: React.ReactNode }) {
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em] ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}

export function PageHeader({
  eyebrow,
  title,
  intro,
  badges,
  actions,
}: {
  eyebrow: string;
  title: string;
  intro: string;
  badges?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="max-w-4xl">
      <div className="flex flex-wrap items-center gap-2">
        <p className="eyebrow">{eyebrow}</p>
        {badges}
      </div>
      <h1 className="mt-2.5 text-[26px] font-medium leading-tight tracking-[-0.02em] text-ink md:text-[30px]">
        {title}
      </h1>
      <p className="mt-2.5 max-w-3xl text-[14px] leading-relaxed text-ink-soft">{intro}</p>
      {actions ? <div className="mt-4 flex flex-wrap gap-2">{actions}</div> : null}
    </header>
  );
}

export function Panel({
  title,
  note,
  action,
  children,
  className = "",
}: {
  title?: string;
  note?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`card min-w-0 p-5 ${className}`}>
      {title ? (
        <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-medium text-ink">{title}</h2>
            {note ? <p className="mt-1 max-w-2xl text-[12px] leading-relaxed text-ink-soft">{note}</p> : null}
          </div>
          {action}
        </div>
      ) : null}
      {children}
    </section>
  );
}

export function Stat({
  label,
  value,
  unit,
  note,
  tone,
}: {
  label: string;
  value: string;
  unit?: string;
  note?: string;
  tone?: "water" | "heat" | "positive" | "warning";
}) {
  const toneClass =
    tone === "water" ? "text-water" : tone === "heat" ? "text-heat" : tone === "positive" ? "text-positive" : tone === "warning" ? "text-warning" : "text-ink";
  return (
    <div className="border-t border-rule pt-8">
      <dt className="data-label">{label}</dt>
      <dd className={`mt-1 font-mono text-[22px] leading-none tracking-tight ${toneClass}`}>
        {value}
        {unit ? <span className="ml-1 font-sans text-[12px] text-ink-faint">{unit}</span> : null}
      </dd>
      {note ? <p className="mt-2 text-[11.5px] leading-snug text-ink-soft">{note}</p> : null}
    </div>
  );
}

export function Unavailable({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="border border-dashed border-rule-strong bg-paper px-4 py-4">
      <p className="data-label">Not available</p>
      <h3 className="mt-1 text-[14px] font-medium text-ink">{title}</h3>
      <p className="mt-1 text-[12.5px] leading-relaxed text-ink-soft">{detail}</p>
    </div>
  );
}

export function SourceLine({ children }: { children: React.ReactNode }) {
  return (
    <p className="mt-3 border-t border-rule pt-2.5 text-[11px] leading-relaxed text-ink-faint">{children}</p>
  );
}

export function EmptyState({
  title,
  detail,
  href,
  linkLabel,
}: {
  title: string;
  detail: string;
  href?: string;
  linkLabel?: string;
}) {
  return (
    <div className="border border-rule bg-paper px-4 py-6">
      <p className="text-[14px] font-medium text-ink">{title}</p>
      <p className="mt-1 max-w-2xl text-[12.5px] leading-relaxed text-ink-soft">{detail}</p>
      {href && linkLabel ? (
        <Link href={href} className="mt-3 inline-block font-mono text-[11px] uppercase tracking-[0.08em] text-brand underline underline-offset-2">
          {linkLabel}
        </Link>
      ) : null}
    </div>
  );
}

export function KeyValue({ rows }: { rows: Array<[string, React.ReactNode]> }) {
  return (
    <dl className="divide-y divide-rule">
      {rows.map(([key, value]) => (
        <div key={key} className="flex items-start justify-between gap-4 py-2 first:pt-0 last:pb-0">
          <dt className="text-[12px] text-ink-soft">{key}</dt>
          <dd className="max-w-[62%] text-right text-[12px] text-ink">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
