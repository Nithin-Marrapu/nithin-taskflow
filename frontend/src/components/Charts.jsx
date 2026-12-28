/**
 * Small charts drawn with plain SVG (no chart library to install).
 *
 *   WeeklyBarChart  tasks created vs. completed per week (dashboard)
 *   BurndownChart   open tasks left per day, with the "ideal" line (project page)
 *
 * Both scale to the width of their card (SVG viewBox) and take their colours
 * from CSS classes, so they follow the light/dark theme automatically.
 * Hover any bar or point to see its exact numbers (SVG <title> tooltip).
 * Animations (CSS): bars grow up from the axis one after another, and the
 * burndown line draws itself from left to right.
 */

// Drawing area inside the SVG, in viewBox units. The SVG is stretched to the
// card's width, so a full-width card uses a wider viewBox to keep text the same size.
const HEIGHT = 240;
const PAD = { top: 16, right: 16, bottom: 36, left: 36 };
const PLOT_H = HEIGHT - PAD.top - PAD.bottom;

/** Width of the drawing: wide for full-width cards, normal for half-width ones. */
function chartWidth(wide) {
  return wide ? 1100 : 560;
}

/** "2026-12-14" → "14 Dec" */
function shortDate(isoDay) {
  const [year, month, day] = isoDay.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

/** Whole-number axis ticks from 0 up to the first tick at or above `max` (about 4 of them). */
function niceTicks(max) {
  const step = Math.max(1, Math.ceil(max / 4));
  const ticks = [0];
  while (ticks[ticks.length - 1] < Math.max(max, 1)) ticks.push(ticks[ticks.length - 1] + step);
  return ticks;
}

/** Horizontal grid lines with their numbers on the left. */
function YAxis({ ticks, width }) {
  const top = ticks[ticks.length - 1];
  return ticks.map((tick) => {
    const y = PAD.top + PLOT_H - (tick / top) * PLOT_H;
    return (
      <g key={tick}>
        <line x1={PAD.left} x2={width - PAD.right} y1={y} y2={y} className="chart-grid" />
        <text x={PAD.left - 8} y={y + 4} textAnchor="end" className="chart-label">{tick}</text>
      </g>
    );
  });
}

/** Coloured squares explaining what each colour means. */
function Legend({ items }) {
  return (
    <div className="chart-legend">
      {items.map((item) => (
        <span key={item.label}><i className={`legend-swatch ${item.className}`} />{item.label}</span>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Weekly bars: two bars per week (created, completed)
// ---------------------------------------------------------------------------
export function WeeklyBarChart({ points, wide = false }) {
  if (!points?.length) return <p className="muted small">No data yet.</p>;

  const WIDTH = chartWidth(wide);
  const PLOT_W = WIDTH - PAD.left - PAD.right;
  const ticks = niceTicks(Math.max(...points.map((p) => Math.max(p.created, p.completed))));
  const top = ticks[ticks.length - 1];
  const slot = PLOT_W / points.length; // width given to each week
  const barWidth = Math.min(22, slot / 3);
  const barHeight = (value) => (value / top) * PLOT_H;

  return (
    <div>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="chart" role="img" aria-label="Tasks created and completed per week">
        <YAxis ticks={ticks} width={WIDTH} />
        {points.map((point, index) => {
          const center = PAD.left + slot * index + slot / 2;
          const base = PAD.top + PLOT_H;
          return (
            <g key={point.week_start}>
              <rect x={center - barWidth - 2} y={base - barHeight(point.created)} width={barWidth}
                height={barHeight(point.created)} rx="3" className="bar-created bar-grow" style={{ animationDelay: `${index * 60}ms` }}>
                <title>{`Week of ${shortDate(point.week_start)}: ${point.created} created`}</title>
              </rect>
              <rect x={center + 2} y={base - barHeight(point.completed)} width={barWidth}
                height={barHeight(point.completed)} rx="3" className="bar-completed bar-grow" style={{ animationDelay: `${index * 60 + 30}ms` }}>
                <title>{`Week of ${shortDate(point.week_start)}: ${point.completed} completed`}</title>
              </rect>
              <text x={center} y={HEIGHT - 12} textAnchor="middle" className="chart-label">{shortDate(point.week_start)}</text>
            </g>
          );
        })}
      </svg>
      <Legend items={[{ label: "Created", className: "bar-created" }, { label: "Completed", className: "bar-completed" }]} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Burndown: remaining tasks per day (solid) vs. the ideal line (dashed)
// ---------------------------------------------------------------------------
export function BurndownChart({ points, deadline, wide = false }) {
  if (!points?.length) return <p className="muted small">No data yet.</p>;

  const WIDTH = chartWidth(wide);
  const PLOT_W = WIDTH - PAD.left - PAD.right;
  const values = points.flatMap((p) => [p.remaining, p.ideal ?? 0]);
  const ticks = niceTicks(Math.max(...values));
  const top = ticks[ticks.length - 1];
  const x = (index) => PAD.left + (index / Math.max(1, points.length - 1)) * PLOT_W;
  const y = (value) => PAD.top + PLOT_H - (value / top) * PLOT_H;

  // SVG path "M x0 y0 L x1 y1 ..." through the given values.
  const linePath = (pick) =>
    points
      .map((point, index) => [index, pick(point)])
      .filter(([, value]) => value !== null && value !== undefined)
      .map(([index, value], i) => `${i === 0 ? "M" : "L"} ${x(index).toFixed(1)} ${y(value).toFixed(1)}`)
      .join(" ");

  const labelEvery = Math.ceil(points.length / 6); // about 6 date labels along the bottom
  const hasIdeal = points.some((p) => p.ideal !== null);

  return (
    <div>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="chart" role="img" aria-label="Burndown: open tasks left per day">
        <YAxis ticks={ticks} width={WIDTH} />
        {hasIdeal && <path d={linePath((p) => p.ideal)} className="line-ideal" />}
        {/* pathLength="1" lets CSS draw the line from 0% to 100% of its length */}
        <path d={linePath((p) => p.remaining)} className="line-remaining line-draw" pathLength="1" />
        {points.map((point, index) => (
          <g key={point.day}>
            <circle cx={x(index)} cy={y(point.remaining)} r="3" className="dot-remaining dot-pop" style={{ animationDelay: `${300 + index * 25}ms` }}>
              <title>{`${shortDate(point.day)}: ${point.remaining} open, ${point.completed} done`}</title>
            </circle>
            {index % labelEvery === 0 && (
              <text x={x(index)} y={HEIGHT - 12} textAnchor="middle" className="chart-label">{shortDate(point.day)}</text>
            )}
          </g>
        ))}
      </svg>
      <Legend
        items={[
          { label: "Open tasks left", className: "line-remaining-swatch" },
          ...(hasIdeal ? [{ label: `Ideal pace to deadline (${shortDate(deadline)})`, className: "line-ideal-swatch" }] : []),
        ]}
      />
      {!hasIdeal && <p className="muted small">Set a project deadline to see the ideal pace line.</p>}
    </div>
  );
}
