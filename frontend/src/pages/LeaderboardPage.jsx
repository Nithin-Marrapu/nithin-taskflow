/**
 * Team leaderboard, visible in both panels.
 *
 * - Period switch: this week / this month / all time
 * - Podium with gold, silver and bronze cards for the top three
 * - Full ranking table with badges; the logged-in employee's row is highlighted
 * - "How points work" so the scoring is transparent
 */
import { useEffect, useState } from "react";

import { leaderboardApi } from "../api/index.js";
import { EmptyState, ErrorBox } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { initials } from "../utils/format.js";

const PERIODS = [
  { value: "week", label: "This week" },
  { value: "month", label: "This month" },
  { value: "all", label: "All time" },
];

// How each badge code from the API is shown.
const BADGES = {
  top_performer: { icon: "🏆", label: "Top performer" },
  always_on_time: { icon: "⏱️", label: "Always on time" },
  high_priority_hero: { icon: "🔥", label: "High-priority hero" },
};

const MEDALS = { 1: "🥇", 2: "🥈", 3: "🥉" };

// Small coloured tags for a person's badges.
function BadgeList({ badges }) {
  if (badges.length === 0) return <span className="muted small">—</span>;
  return (
    <div className="badge-list">
      {badges.map((code) => (
        <span key={code} className="award" title={BADGES[code]?.label}>
          {BADGES[code]?.icon} {BADGES[code]?.label}
        </span>
      ))}
    </div>
  );
}

// One of the three podium cards.
function PodiumCard({ entry, place, isMe }) {
  return (
    <div className={`podium-card podium-${place} ${isMe ? "podium-me" : ""}`}>
      <div className="podium-medal">{MEDALS[entry.rank] ?? `#${entry.rank}`}</div>
      <span className="avatar podium-avatar">{initials(entry.full_name)}</span>
      <div className="podium-name">{entry.full_name}{isMe && " (you)"}</div>
      <div className="muted small">{entry.job_title || "Employee"}</div>
      <div className="podium-points">{entry.points}<span> pts</span></div>
      <div className="muted small">{entry.completed} {entry.completed === 1 ? "task" : "tasks"} done · {entry.on_time_rate}% on time</div>
    </div>
  );
}

// The page: loads the leaderboard for the chosen period.
export default function LeaderboardPage() {
  const { user } = useAuth();
  const [period, setPeriod] = useState("month");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  // Reload whenever the period changes.
  useEffect(() => {
    setData(null);
    leaderboardApi.get(period).then(setData).catch((err) => setError(err.message));
  }, [period]);

  const entries = data?.entries ?? [];
  const hasScores = entries.some((e) => e.points > 0);
  // Podium order on screen: 2nd, 1st, 3rd (winner in the middle, raised).
  const podium = [entries[1], entries[0], entries[2]].filter(Boolean);
  const placeOf = (entry) => entries.indexOf(entry) + 1;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Leaderboard 🏆</h1>
          <p className="muted">Points for completed tasks. Finish on time for a bonus.</p>
        </div>
        <div className="segmented" role="group" aria-label="Choose period">
          {PERIODS.map((p) => (
            <button
              key={p.value}
              className={`segment ${period === p.value ? "segment-active" : ""}`}
              onClick={() => setPeriod(p.value)}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      <ErrorBox message={error} />

      {data === null && !error ? (
        <div className="page-loading">Loading leaderboard…</div>
      ) : !hasScores ? (
        <EmptyState title="No completed tasks in this period yet" hint="Complete a task to get on the board!" />
      ) : (
        <>
          {/* ---------------- Podium ---------------- */}
          <div className="podium">
            {podium.map((entry) => (
              <PodiumCard key={entry.user_id} entry={entry} place={placeOf(entry)} isMe={entry.user_id === user.id} />
            ))}
          </div>

          {/* ---------------- Full ranking ---------------- */}
          <section className="card">
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Rank</th><th>Name</th><th>Points</th><th>Completed</th><th>On time</th><th>Badges</th>
                  </tr>
                </thead>
                <tbody>
                  {entries.map((entry) => (
                    <tr key={entry.user_id} className={entry.user_id === user.id ? "row-me" : ""}>
                      <td className="rank-cell">{MEDALS[entry.rank] ?? entry.rank}</td>
                      <td>
                        <div className="person">
                          <span className="avatar avatar-small">{initials(entry.full_name)}</span>
                          <div>
                            <div>{entry.full_name}{entry.user_id === user.id && <span className="you-tag">You</span>}</div>
                            <div className="muted small">{entry.job_title || "—"}</div>
                          </div>
                        </div>
                      </td>
                      <td className="points-cell">{entry.points}</td>
                      <td>{entry.completed}</td>
                      <td>{entry.on_time_rate}%</td>
                      <td><BadgeList badges={entry.badges} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {/* ---------------- Scoring rules ---------------- */}
      {data && (
        <section className="card scoring">
          <h2>How points work</h2>
          <div className="scoring-grid">
            <div><strong>{data.points_per_priority.high}</strong> High priority task</div>
            <div><strong>{data.points_per_priority.medium}</strong> Medium priority task</div>
            <div><strong>{data.points_per_priority.low}</strong> Low priority task</div>
            <div><strong>+{data.on_time_bonus}</strong> Finished on or before the due date</div>
          </div>
          <div className="scoring-badges">
            {Object.entries(BADGES).map(([code, badge]) => (
              <span key={code} className="award">{badge.icon} {badge.label}</span>
            ))}
            <span className="muted small">
              Top performer: rank 1 · Always on time: every dated task on time (2+) · High-priority hero: 2+ high-priority tasks
            </span>
          </div>
        </section>
      )}
    </div>
  );
}
