import React, { useState } from 'react'
import { useApi } from '../hooks/useApi'
import { api } from '../utils/api'
import ScoreBadge from '../components/ScoreBadge'

export default function Failures() {
  const [metric, setMetric] = useState('overall_score')
  const [threshold, setThreshold] = useState(0.5)
  const params = `metric=${metric}&threshold=${threshold}`
  const { data, loading } = useApi(() => api.getFailures(params), [metric, threshold])

  return (
    <div>
      <div className="page-header">
        <h2>Failure Explorer</h2>
        <p>Identify low-scoring queries and potential hallucinations</p>
      </div>

      <div className="filters">
        <select className="filter-select" value={metric} onChange={e => setMetric(e.target.value)}>
          <option value="overall_score">Overall Score</option>
          <option value="faithfulness">Faithfulness</option>
          <option value="answer_relevance">Answer Relevance</option>
          <option value="context_relevance">Context Relevance</option>
        </select>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, color: 'var(--text-secondary)' }}>
          Threshold:
          <input
            type="number"
            className="filter-input"
            value={threshold}
            onChange={e => setThreshold(parseFloat(e.target.value) || 0)}
            step="0.1"
            min="0"
            max="1"
            style={{ width: 70 }}
          />
        </label>
        <span style={{ fontSize: 13, color: 'var(--text-muted)', alignSelf: 'center' }}>
          {data?.total || 0} failures found
        </span>
      </div>

      <div className="card">
        {loading ? (
          <div className="loading">Loading...</div>
        ) : (
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>Query</th>
                  <th>Answer</th>
                  <th>Model</th>
                  <th>Faith.</th>
                  <th>Ans. Rel.</th>
                  <th>Ctx. Rel.</th>
                  <th>Overall</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {(data?.failures || []).map(f => (
                  <tr key={f.interaction_id}>
                    <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {f.query}
                    </td>
                    <td style={{ maxWidth: 250, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {f.generated_answer}
                    </td>
                    <td>{f.model_name}</td>
                    <td><ScoreBadge score={f.scores.faithfulness} /></td>
                    <td><ScoreBadge score={f.scores.answer_relevance} /></td>
                    <td><ScoreBadge score={f.scores.context_relevance} /></td>
                    <td><ScoreBadge score={f.scores.overall_score} /></td>
                    <td style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                      {new Date(f.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
                {(!data?.failures || data.failures.length === 0) && (
                  <tr><td colSpan="8" style={{ textAlign: 'center', color: 'var(--text-muted)' }}>No failures found</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
