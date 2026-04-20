import React from 'react'

export default function ScoreBadge({ score, label }) {
  if (score == null) return <span className="badge">N/A</span>

  const cls = score >= 0.7 ? 'badge-success' : score >= 0.4 ? 'badge-warning' : 'badge-danger'
  return (
    <span className={`badge ${cls}`} title={label}>
      {(score * 100).toFixed(1)}%
    </span>
  )
}

export function ScoreValue({ score }) {
  if (score == null) return <span style={{ color: 'var(--text-muted)' }}>—</span>
  const cls = score >= 0.7 ? 'score-high' : score >= 0.4 ? 'score-mid' : 'score-low'
  return <span className={cls}>{(score * 100).toFixed(1)}%</span>
}
