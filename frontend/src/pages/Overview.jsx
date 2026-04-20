import React, { useState } from 'react'
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { useApi } from '../hooks/useApi'
import { api } from '../utils/api'
import { ScoreValue } from '../components/ScoreBadge'

export default function Overview() {
  const [granularity, setGranularity] = useState('day')
  const { data: metrics, loading } = useApi(() => api.getMetrics(`granularity=${granularity}`), [granularity])
  const { data: stats } = useApi(() => api.getLoggingStats(), [])

  if (loading) return <div className="loading">Loading metrics...</div>

  const summary = metrics?.summary || {}
  const chartData = (metrics?.data || []).map(d => ({
    ...d,
    period: d.period?.split('T')[0] || d.period,
    faithfulness: d.avg_faithfulness ? +(d.avg_faithfulness * 100).toFixed(1) : null,
    relevance: d.avg_answer_relevance ? +(d.avg_answer_relevance * 100).toFixed(1) : null,
    context: d.avg_context_relevance ? +(d.avg_context_relevance * 100).toFixed(1) : null,
    overall: d.avg_overall_score ? +(d.avg_overall_score * 100).toFixed(1) : null,
  }))

  return (
    <div>
      <div className="page-header">
        <h2>Overview</h2>
        <p>RAG system performance at a glance</p>
      </div>

      {/* Summary Stats */}
      <div className="grid-4">
        <div className="card">
          <div className="card-title">Faithfulness</div>
          <div className="stat-value"><ScoreValue score={summary.avg_faithfulness} /></div>
          <div className="stat-label">Average across all queries</div>
        </div>
        <div className="card">
          <div className="card-title">Answer Relevance</div>
          <div className="stat-value"><ScoreValue score={summary.avg_answer_relevance} /></div>
          <div className="stat-label">Average across all queries</div>
        </div>
        <div className="card">
          <div className="card-title">Context Relevance</div>
          <div className="stat-value"><ScoreValue score={summary.avg_context_relevance} /></div>
          <div className="stat-label">Average across all queries</div>
        </div>
        <div className="card">
          <div className="card-title">Total Queries</div>
          <div className="stat-value" style={{ color: 'var(--accent-cyan)' }}>
            {summary.total_queries || stats?.total_interactions || 0}
          </div>
          <div className="stat-label">{(stats?.models || []).length} models, {(stats?.retrievers || []).length} retrievers</div>
        </div>
      </div>

      {/* Time Series Chart */}
      <div className="card" style={{ marginBottom: 24 }}>
        <div className="card-header">
          <span className="card-title">Metrics Over Time</span>
          <select className="filter-select" value={granularity} onChange={e => setGranularity(e.target.value)}>
            <option value="hour">Hourly</option>
            <option value="day">Daily</option>
            <option value="week">Weekly</option>
            <option value="month">Monthly</option>
          </select>
        </div>
        {chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height={350}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="period" stroke="var(--text-muted)" fontSize={12} />
              <YAxis stroke="var(--text-muted)" fontSize={12} domain={[0, 100]} unit="%" />
              <Tooltip
                contentStyle={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8 }}
                labelStyle={{ color: 'var(--text-primary)' }}
              />
              <Legend />
              <Line type="monotone" dataKey="faithfulness" stroke="var(--accent-green)" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="relevance" stroke="var(--accent-blue)" strokeWidth={2} dot={false} name="Answer Relevance" />
              <Line type="monotone" dataKey="context" stroke="var(--accent-purple)" strokeWidth={2} dot={false} name="Context Relevance" />
              <Line type="monotone" dataKey="overall" stroke="var(--accent-cyan)" strokeWidth={2} dot={false} name="Overall" />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="loading">No data yet. Log some RAG interactions to get started.</div>
        )}
      </div>
    </div>
  )
}
