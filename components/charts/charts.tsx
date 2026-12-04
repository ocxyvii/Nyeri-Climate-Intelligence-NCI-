/**
 * Deliberately small SVG chart set. Values come straight from stored results;
 * gaps are gaps. Null months break the line and are listed in the table rather
 * than interpolated.
 */

export type Point = { label: string; value: number | null };

function extent(values: Array<number | null>): [number, number] {
  const present = values.filter((value): value is number => value !== null && Number.isFinite(value));
  if (present.length === 0) return [0, 1];
  let min = Math.min(...present);
  let max = Math.max(...present);
  if (min === max) {
    min -= 1;
    max += 1;
  }
  return [min, max];
}

export function LineChart({
  points,
  unit,
  height = 200,
  color = "var(--rain)",
  ariaLabel,
  zeroLine = false,
}: {
  points: Point[];
  unit: string;
  height?: number;
  color?: string;
  ariaLabel: string;
  zeroLine?: boolean;
}) {
  const width = 1000;
  const pad = { left: 8, right: 8, top: 12, bottom: 22 };
  const values = points.map((point) => point.value);
  const [rawMin, rawMax] = extent(values);
  const includeZero = zeroLine || rawMin < 0;
  const min = includeZero ? Math.min(rawMin, 0) : rawMin;
  const max = Math.max(rawMax, 0);
  const span = max - min || 1;
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  const x = (index: number) => pad.left + (points.length <= 1 ? innerW / 2 : (index / (points.length - 1)) * innerW);
  const y = (value: number) => pad.top + innerH - ((value - min) / span) * innerH;

  const segments: string[] = [];
  let current: string[] = [];
  points.forEach((point, index) => {
    if (point.value === null) {
      if (current.length > 1) segments.push(current.join(" "));
      current = [];
      return;
    }
    current.push(`${current.length === 0 ? "M" : "L"}${x(index).toFixed(1)},${y(point.value).toFixed(1)}`);
  });
  if (current.length > 1) segments.push(current.join(" "));

  const ticks = [max, min + span / 2, min];
  const first = points[0]?.label ?? "";
  const middle = points[Math.floor((points.length - 1) / 2)]?.label ?? "";
  const last = points[points.length - 1]?.label ?? "";

  return (
    <div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full"
        style={{ height }}
        role="img"
        aria-label={ariaLabel}
        preserveAspectRatio="none"
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={pad.left}
              x2={width - pad.right}
              y1={y(tick)}
              y2={y(tick)}
              stroke="var(--grid)"
              strokeWidth={1}
              vectorEffect="non-scaling-stroke"
            />
          </g>
        ))}
        {min < 0 && max > 0 ? (
          <line
            x1={pad.left}
            x2={width - pad.right}
            y1={y(0)}
            y2={y(0)}
            stroke="var(--ink-faint)"
            strokeWidth={1}
            strokeDasharray="3 3"
            vectorEffect="non-scaling-stroke"
          />
        ) : null}
        {segments.map((segment) => (
          <path
            key={segment.slice(0, 24)}
            d={segment}
            fill="none"
            stroke={color}
            strokeWidth={1.8}
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {points.map((point, index) =>
          point.value === null ? (
            <circle
              key={`${point.label}-${index}`}
              cx={x(index)}
              cy={pad.top + innerH}
              r={2}
              fill="transparent"
            >
              <title>{`${point.label}: missing`}</title>
            </circle>
          ) : (
            <circle key={`${point.label}-${index}`} cx={x(index)} cy={y(point.value)} r={2.2} fill={color}>
              <title>{`${point.label}: ${point.value.toFixed(2)} ${unit}`}</title>
            </circle>
          ),
        )}
      </svg>

      <div className="flex justify-between font-mono text-[10px] text-ink-faint">
        <span>{first}</span>
        <span className="hidden sm:inline">{middle}</span>
        <span>{last}</span>
      </div>
      <div className="mt-1 flex justify-between font-mono text-[9.5px] text-ink-faint">
        <span>min {min.toFixed(1)} {unit}</span>
        <span>{points.filter((point) => point.value === null).length} missing period(s)</span>
        <span>max {max.toFixed(1)} {unit}</span>
      </div>
    </div>
  );
}

export function BarChart({
  points,
  unit,
  height = 180,
  ariaLabel,
  color = "var(--rain)",
  diverging = false,
}: {
  points: Point[];
  unit: string;
  height?: number;
  ariaLabel: string;
  color?: string;
  diverging?: boolean;
}) {
  const values = points.map((point) => point.value);
  const [rawMin, rawMax] = extent(values);
  const min = diverging ? Math.min(rawMin, 0) : Math.min(0, rawMin);
  const max = Math.max(rawMax, 0);
  const span = max - min || 1;
  const positiveHeight = (max / span) * 100;
  const negativeHeight = (Math.abs(min) / span) * 100;

  return (
    <div>
      <div
        className="relative flex items-end gap-[3px] border-b border-rule"
        style={{ height }}
        role="img"
        aria-label={ariaLabel}
      >
        {points.map((point, index) => {
          if (point.value === null) {
            return (
              <div key={`${point.label}-${index}`} className="flex h-full flex-1 items-end" title={`${point.label}: missing`}>
                <div className="h-px w-full bg-rule-strong" />
              </div>
            );
          }
          const positive = point.value >= 0;
          const ratio = (Math.abs(point.value) / span) * 100;
          const style = positive
            ? { height: `${Math.max((ratio / positiveHeight) * 100, 1)}%`, background: color }
            : { height: `${Math.max((ratio / negativeHeight) * 100, 1)}%`, background: "var(--heat)" };
          return (
            <div
              key={`${point.label}-${index}`}
              className="flex h-full flex-1 flex-col justify-end"
              title={`${point.label}: ${point.value.toFixed(1)} ${unit}`}
            >
              {!positive ? <div className="w-full" style={style} /> : <div className="w-full" style={style} />}
            </div>
          );
        })}
      </div>
      <div className="mt-1 flex justify-between font-mono text-[10px] text-ink-faint">
        <span>{points[0]?.label ?? ""}</span>
        <span>{points[points.length - 1]?.label ?? ""}</span>
      </div>
      <p className="mt-1 font-mono text-[9.5px] text-ink-faint">
        range {min.toFixed(1)} to {max.toFixed(1)} {unit}
      </p>
    </div>
  );
}

export function ChartTable({
  points,
  unit,
  label = "period",
}: {
  points: Point[];
  unit: string;
  label?: string;
}) {
  return (
    <details className="mt-3 border-t border-rule pt-2">
      <summary className="cursor-pointer font-mono text-[10px] uppercase tracking-[0.1em] text-ink-soft">
        Data table
      </summary>
      <div className="mt-2 max-h-64 overflow-auto">
        <table className="w-full border-collapse text-left text-[12px]">
          <thead>
            <tr className="border-b border-rule font-mono text-[10px] uppercase tracking-[0.1em] text-ink-faint">
              <th scope="col" className="px-1.5 py-1.5">{label}</th>
              <th scope="col" className="px-1.5 py-1.5 text-right">value ({unit})</th>
            </tr>
          </thead>
          <tbody>
            {points.map((point, index) => (
              <tr key={`${point.label}-${index}`} className="border-b border-rule/60 last:border-0">
                <td className="px-1.5 py-1.5 text-ink-soft">{point.label}</td>
                <td className="px-1.5 py-1.5 text-right font-mono text-ink">
                  {point.value === null ? "missing" : point.value.toFixed(2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
