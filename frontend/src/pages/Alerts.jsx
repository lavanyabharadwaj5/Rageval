import React, { useState } from 'react'
import { useApi } from '../hooks/useApi'
import { api } from '../utils/api'

export default function Alerts() {
  const { data: rules, refetch: refetchRules } = useApi(() => api.getAlertRules(), [])
  const { data: events, refetch: refetchEvents } = useApi(() => api.getAlertEvents(), [])
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({
    name: '', metric: 'faithfulness', operator: 'lt', threshold: 0.7, window_minutes: 60, cooldown_minutes: 30,
  })

  const handleCreate = async (e) => {
    e.preventDefault()
    await api.createAlertRule({ ...form, threshold: parseFloat(form.threshold) })
    setShowForm(false)
    setForm({ name: '', metric: 'faithfulness', operator: 'lt', threshold: 0.7, window_minutes: 60, cooldown_minutes: 30 })
    refetchRules()
  }

  const handleToggle = async (id) => {
    await api.toggleAlertRule(id)
    refetchRules()
  }

  const handleDelete = async (id) => {
    await api.deleteAlertRule(id)
    refetchRules()
  }

  const handleAcknowledge = async (id) => {
    await api.acknowledgeAlert(id)
    refetchEvents()
  }

  return (
    <div>
      <div className="page-header">
        <h2>Alerts</h2>
        <p>Configure metric threshold alerts and view triggered events</p>
      </div>

      {/* Alert Rules */}
      <div className="card" style={{ marginBottom: 24 }}>
        <div className="card-header">
          <span className="card-title">Alert Rules</span>
          <button className="btn btn-primary btn-sm" onClick={() => setShowForm(!showForm)}>
            {showForm ? 'Cancel' : '+ New Rule'}
          </button>
        </div>

        {showForm && (
          <form onSubmit={handleCreate} style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12, marginBottom: 16, padding: 16, background: 'var(--bg-secondary)', borderRadius: 8 }}>
            <input className="filter-input" placeholder="Rule name" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} required />
            <select className="filter-select" value={form.metric} onChange={e => setForm({ ...form, metric: e.target.value })}>
              <option value="faithfulness">Faithfulness</option>
              <option value="answer_relevance">Answer Relevance</option>
              <option value="context_relevance">Context Relevance</option>
              <option value="overall_score">Overall Score</option>
            </select>
            <div style={{ display: 'flex', gap: 8 }}>
              <select className="filter-select" value={form.operator} onChange={e => setForm({ ...form, operator: e.target.value })} style={{ width: 60 }}>
                <option value="lt">&lt;</option>
                <option value="lte">&le;</option>
                <option value="gt">&gt;</option>
                <option value="gte">&ge;</option>
              </select>
              <input className="filter-input" type="number" step="0.1" min="0" max="1" value={form.threshold} onChange={e => setForm({ ...form, threshold: e.target.value })} style={{ width: 80 }} />
            </div>
            <input className="filter-input" type="number" placeholder="Window (min)" value={form.window_minutes} onChange={e => setForm({ ...form, window_minutes: parseInt(e.target.value) })} />
            <input className="filter-input" type="number" placeholder="Cooldown (min)" value={form.cooldown_minutes} onChange={e => setForm({ ...form, cooldown_minutes: parseInt(e.target.value) })} />
            <button type="submit" className="btn btn-primary">Create Rule</button>
          </form>
        )}

        <div className="table-container">
          <table>
            <thead>
              <tr><th>Name</th><th>Metric</th><th>Condition</th><th>Window</th><th>Status</th><th>Actions</th></tr>
            </thead>
            <tbody>
              {(rules || []).map(r => (
                <tr key={r.id}>
                  <td><strong>{r.name}</strong></td>
                  <td>{r.metric}</td>
                  <td>{r.operator} {r.threshold}</td>
                  <td>{r.window_minutes}min</td>
                  <td><span className={`badge ${r.enabled ? 'badge-success' : 'badge-warning'}`}>{r.enabled ? 'Active' : 'Disabled'}</span></td>
                  <td>
                    <button className="btn btn-sm" onClick={() => handleToggle(r.id)} style={{ marginRight: 8 }}>{r.enabled ? 'Disable' : 'Enable'}</button>
                    <button className="btn btn-sm" style={{ color: 'var(--accent-red)' }} onClick={() => handleDelete(r.id)}>Delete</button>
                  </td>
                </tr>
              ))}
              {(!rules || rules.length === 0) && (
                <tr><td colSpan="6" style={{ textAlign: 'center', color: 'var(--text-muted)' }}>No alert rules configured</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Alert Events */}
      <div className="card">
        <div className="card-title" style={{ marginBottom: 16 }}>Recent Alert Events</div>
        <div className="table-container">
          <table>
            <thead>
              <tr><th>Time</th><th>Rule</th><th>Value</th><th>Message</th><th>Status</th><th>Action</th></tr>
            </thead>
            <tbody>
              {(events || []).map(e => (
                <tr key={e.id}>
                  <td style={{ fontSize: 12, color: 'var(--text-muted)' }}>{new Date(e.triggered_at).toLocaleString()}</td>
                  <td>{e.rule_name}</td>
                  <td>{(e.metric_value * 100).toFixed(1)}%</td>
                  <td style={{ maxWidth: 300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{e.message}</td>
                  <td><span className={`badge ${e.acknowledged ? 'badge-success' : 'badge-danger'}`}>{e.acknowledged ? 'Acked' : 'Active'}</span></td>
                  <td>{!e.acknowledged && <button className="btn btn-sm" onClick={() => handleAcknowledge(e.id)}>Ack</button>}</td>
                </tr>
              ))}
              {(!events || events.length === 0) && (
                <tr><td colSpan="6" style={{ textAlign: 'center', color: 'var(--text-muted)' }}>No alerts triggered</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
