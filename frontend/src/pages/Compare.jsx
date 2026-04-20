import React from 'react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { useApi } from '../hooks/useApi'
import { api } from '../utils/api'
import { ScoreValue } from '../components/ScoreBadge'

export default function Compare() {
  const { data, loading } = useApi(() => api.getComparison(), [])

  const chartData = (data?.comparisons || []).map(c => ({
    name: `${c.model_name} / ${c.retriever_name}`,
    Faithfulness: c.avg_faithfulness ? +(c.avg_faithfulness * 100).toFixed(1) : 0,
    'Answer Rel.': c.avg_answer_relevance ? +(c.avg_answer_relevance * 100).toFixed(1) : 0,
    'Context Rel.': c.avg_context_relevance ? +(c.avg_context_relevance * 100).toFixed(1) : 0,
    Overall: c.avg_overall_score ? +(c.avg_overall_score * 100).toFixed(1) : 0,
  }))

  return (
    <div>
      <div className="page-header">
        <h2>Model Comparison</h2>
        <p>Compare performance across models and retrievers</p>
      </div>

      {loading ? (
        <div className="loading">Loading...</div>
      ) : (
        <>
          {/* Chart */}
          {chartData.length > 0 && (
            <div className="card" style={{ marginBottom: 24 }}>
              <div className="card-title">Performance Comparison</div>
              <ResponsiveContainer width="100%" height={350}>
                <BarChart data={chartData} layout="vertical" margin={{ left: 120 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis type="number" domain={[0, 100]} unit="%" stroke="var(--text-muted)" fontSize={12} />
                  <YAxis type="category" dataKey="name" stroke="var(--text-muted)" fontSize={12} width={120} />
                  <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8 }} />
                  <Legend />
                  <Bar dataKey="Faithfulness" fill="var(--accent-green)" barSize={12} />
                  <Bar dataKey="Answer Rel." fill="var(--accent-blue)" barSize={12} />
                  <Bar dataKey="Context Rel." fill="var(--accent-purple)" barSize={12} />
                  <Bar dataKey="Overall" fill="var(--accent-cyan)" barSize={12} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Table */}
          <div className="card">
            <div className="card-title">Detailed Comparison</div>
            <div className="table-container">
              <table>
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>Retriever</th>
                    <th>Faithfulness</th>
                    <th>Answer Rel.</th>
                    <th>Context Rel.</th>
                    <th>Correctness</th>
                    <th>Overall</th>
                    <th>Queries</th>
                    <th>Avg Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {(data?.comparisons || []).map((c, i) => (
                    <tr key={i}>
                      <td><strong>{c.model_name}</strong></td>
                      <td>{c.retriever_name}</td>
                      <td><ScoreValue score={c.avg_faithfulness} /></td>
                      <td><ScoreValue score={c.avg_answer_relevance} /></td>
                      <td><ScoreValue score={c.avg_context_relevance} /></td>
                      <td><ScoreValue score={c.avg_answer_correctness} /></td>
                      <td><ScoreValue score={c.avg_overall_score} /></td>
                      <td>{c.total_queries}</td>
                      <td>{c.avg_latency_ms ? `${c.avg_latency_ms}ms` : '—'}</td>
                    </tr>
                  ))}
                  {(!data?.comparisons || data.comparisons.length === 0) && (
                    <tr><td colSpan="9" style={{ textAlign: 'center', color: 'var(--text-muted)' }}>No data yet</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
