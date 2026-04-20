import React, { useState } from 'react'
import { useApi } from '../hooks/useApi'
import { api } from '../utils/api'
import ScoreBadge from '../components/ScoreBadge'

export default function Queries() {
  const [model, setModel] = useState('')
  const [selected, setSelected] = useState(null)
  const { data: models } = useApi(() => api.getModels(), [])
  const params = model ? `model_name=${model}` : ''
  const { data: interactions, loading } = useApi(() => api.getInteractions(params), [model])

  return (
    <div>
      <div className="page-header">
        <h2>Query Explorer</h2>
        <p>Inspect individual RAG interactions and their evaluation scores</p>
      </div>

      <div className="filters">
        <select className="filter-select" value={model} onChange={e => setModel(e.target.value)}>
          <option value="">All Models</option>
          {(models?.models || []).map(m => <option key={m} value={m}>{m}</option>)}
        </select>
      </div>

      {loading ? (
        <div className="loading">Loading...</div>
      ) : (
        <div className="grid-2">
          {/* Query List */}
          <div className="card">
            <div className="card-title">Interactions</div>
            <div className="table-container" style={{ maxHeight: 600, overflowY: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Query</th>
                    <th>Model</th>
                    <th>Score</th>
                  </tr>
                </thead>
                <tbody>
                  {(interactions || []).map(i => (
                    <tr key={i.id} onClick={() => setSelected(i)} style={{ cursor: 'pointer', background: selected?.id === i.id ? 'var(--bg-hover)' : '' }}>
                      <td style={{ maxWidth: 250, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{i.query}</td>
                      <td>{i.model_name}</td>
                      <td><ScoreBadge score={i.scores?.overall_score} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Detail Panel */}
          <div className="card">
            {selected ? (
              <div>
                <div className="card-title" style={{ marginBottom: 16 }}>Interaction Detail</div>
                <DetailRow label="Query" value={selected.query} />
                <DetailRow label="Answer" value={selected.generated_answer} />
                <DetailRow label="Model" value={selected.model_name} />
                <DetailRow label="Retriever" value={selected.retriever_name} />
                <DetailRow label="Latency" value={`${selected.latency_ms}ms`} />
                {selected.ground_truth && <DetailRow label="Ground Truth" value={selected.ground_truth} />}

                <div style={{ marginTop: 16, padding: '12px 0', borderTop: '1px solid var(--border)' }}>
                  <div className="card-title" style={{ marginBottom: 12 }}>Scores</div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    <ScoreCard label="Faithfulness" score={selected.scores?.faithfulness} />
                    <ScoreCard label="Answer Relevance" score={selected.scores?.answer_relevance} />
                    <ScoreCard label="Context Relevance" score={selected.scores?.context_relevance} />
                    <ScoreCard label="Answer Correctness" score={selected.scores?.answer_correctness} />
                  </div>
                </div>

                <div style={{ marginTop: 16, padding: '12px 0', borderTop: '1px solid var(--border)' }}>
                  <div className="card-title" style={{ marginBottom: 12 }}>Retrieved Documents</div>
                  {(selected.retrieved_documents || []).map((doc, idx) => (
                    <div key={idx} style={{ background: 'var(--bg-secondary)', padding: 10, borderRadius: 6, marginBottom: 8, fontSize: 12 }}>
                      <div style={{ color: 'var(--text-muted)', marginBottom: 4 }}>
                        {doc.source && <span>Source: {doc.source} </span>}
                        {doc.score > 0 && <span>| Score: {doc.score.toFixed(3)}</span>}
                      </div>
                      <div>{doc.content}</div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="loading">Select an interaction to view details</div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function DetailRow({ label, value }) {
  return (
    <div style={{ marginBottom: 10 }}>
      <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13, wordBreak: 'break-word' }}>{value}</div>
    </div>
  )
}

function ScoreCard({ label, score }) {
  if (score == null) return null
  const color = score >= 0.7 ? 'var(--accent-green)' : score >= 0.4 ? 'var(--accent-yellow)' : 'var(--accent-red)'
  return (
    <div style={{ background: 'var(--bg-secondary)', padding: 10, borderRadius: 6 }}>
      <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{label}</div>
      <div style={{ fontSize: 20, fontWeight: 700, color }}>{(score * 100).toFixed(1)}%</div>
    </div>
  )
}
