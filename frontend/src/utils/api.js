const BASE = '/api/v1'

async function request(url, options = {}) {
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Request failed')
  }
  return res.json()
}

export const api = {
  // Logging
  logInteraction: (data) => request('/log', { method: 'POST', body: JSON.stringify(data) }),
  getInteractions: (params = '') => request(`/log/interactions?${params}`),
  getInteraction: (id) => request(`/log/interactions/${id}`),
  getLoggingStats: () => request('/log/stats'),

  // Evaluation
  evaluate: (interactionId) => request('/evaluate', { method: 'POST', body: JSON.stringify({ interaction_id: interactionId }) }),
  batchEvaluate: (data) => request('/evaluate/batch', { method: 'POST', body: JSON.stringify(data) }),

  // Metrics
  getMetrics: (params = '') => request(`/metrics?${params}`),
  getFailures: (params = '') => request(`/metrics/failures?${params}`),
  getComparison: (params = '') => request(`/metrics/compare?${params}`),

  // Alerts
  getAlertRules: () => request('/alerts/rules'),
  createAlertRule: (data) => request('/alerts/rules', { method: 'POST', body: JSON.stringify(data) }),
  deleteAlertRule: (id) => request(`/alerts/rules/${id}`, { method: 'DELETE' }),
  toggleAlertRule: (id) => request(`/alerts/rules/${id}/toggle`, { method: 'PATCH' }),
  getAlertEvents: (params = '') => request(`/alerts/events?${params}`),
  acknowledgeAlert: (id) => request(`/alerts/events/${id}/acknowledge`, { method: 'PATCH' }),

  // General
  getModels: () => request('/models'),

  // Milvus Explorer
  milvusHealth: () => request('/milvus/health'),
  milvusCollections: () => request('/milvus/collections'),
  milvusSchema: (name) => request(`/milvus/collections/${encodeURIComponent(name)}/schema`),
  milvusSearch: (data) => request('/milvus/search', { method: 'POST', body: JSON.stringify(data) }),
  milvusSync: (data) => request('/milvus/sync', { method: 'POST', body: JSON.stringify(data) }),
}
