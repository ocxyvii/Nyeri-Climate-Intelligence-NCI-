"use client";

import { useEffect, useState } from "react";

/**
 * Africa/Nairobi clock. Rendered after mount so the server and browser never
 * disagree about the minute, and so the displayed time is the reader's current
 * time rather than the build time.
 */
export function NairobiClock({ compact = false }: { compact?: boolean }) {
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    const tick = () => setNow(new Date());
    tick();
    const timer = window.setInterval(tick, 30_000);
    return () => window.clearInterval(timer);
  }, []);

  if (!now) {
    return (
      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-faint" aria-hidden>
        Africa/Nairobi
      </span>
    );
  }

  const date = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Africa/Nairobi",
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(now);
  const time = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Africa/Nairobi",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(now);

  return (
    <time dateTime={now.toISOString()} className="font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">
      {compact ? `${time} EAT` : `${date} · ${time} EAT`}
    </time>
  );
}
