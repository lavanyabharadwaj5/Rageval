import React, { useState } from 'react'
import { useApi } from '../hooks/useApi'
import { api } from '../utils/api'

export default function Explorer() {
  const { data: health } = useApi(() => api.milvusHealth(), [])
  const { data: collections, loading } = useApi(() => api.milvusCollections(), [])
  const [selectedCol, setSelectedCol] = useState(null)
  const [expandedTenant, setExpandedTenant] = useState(null)
  const [query, setQuery] = useState('')
  const [searchResults, setSearchResults] = useState(null)
  const [searching, setSearching] = useState(false)
  const [schema, setSchema] = useState(null)
  const [syncing, setSyncing] = useState(false)
  const [syncResult, setSyncResult] = useState(null)

  const handleSync = async (tenantId, botId = null) => {
    if (!confirm(`Sync conversations for ${botId || tenantId} to the dashboard?\nThis will re-retrieve docs from Milvus and log each chat turn.`)) return
    setSyncing(true)
    setSyncResult(null)
    try {
      const result = await api.milvusSync({
        tenant_id: tenantId,
        bot_id: botId,
        model_name: 'gpt-4o',
        top_k: 5,
      })
      setSyncResult(result)
    } catch (err) {
      setSyncResult({ error: err.message })
    } finally {
      setSyncing(false)
    }
  }

  const handleSelectCollection = async (name) => {
    setSelectedCol(name)
    setSearchResults(null)
    try {
      const s = await api.milvusSchema(name)
      setSchema(s)
    } catch (e) {
      setSchema(null)
    }
  }

  const handleSearch = async (e) => {
    e.preventDefault()
    if (!selectedCol || !query) return
    setSearching(true)
    try {
      const outputFields = schema?.fields
        ?.filter(f => !f.dtype.includes('VECTOR') && !f.is_primary)
        ?.map(f => f.name) || ['content', 'source']
      const res = await api.milvusSearch({
        collection: selectedCol,
        query,
        top_k: 5,
        vector_field: 'embedding',
        output_fields: outputFields,
      })
      setSearchResults(res)
    } catch (err) {
      setSearchResults({ error: err.message })
    } finally {
      setSearching(false)
    }
  }

  return (
    <div>
      <div className="page-header">
        <h2>Milvus Explorer</h2>
        <p>
          Browse collections grouped by tenant and run test queries{' '}
          {health?.connected
            ? <span className="badge badge-success">Connected — {health.total_collections} collections</span>
            : <span className="badge badge-danger">Disconnected</span>}
        </p>
      </div>

      {syncing && (
        <div className="card" style={{ marginBottom: 16, borderLeft: '3px solid var(--accent-blue)' }}>
          Syncing... this may take a while (re-retrieves + evaluates each chat turn).
        </div>
      )}
      {syncResult && !syncing && (
        <div className="card" style={{ marginBottom: 16, borderLeft: `3px solid ${syncResult.error ? 'var(--accent-red)' : 'var(--accent-green)'}` }}>
          {syncResult.error ? (
            <div>Sync failed: {syncResult.error}</div>
          ) : (
            <div>
              ✓ Synced <strong>{syncResult.logged}</strong> turns for {syncResult.tenant_id}{syncResult.bot_id && ` / ${syncResult.bot_id}`}.
              {syncResult.skipped > 0 && <span> ({syncResult.skipped} skipped — no matching rag collection)</span>}
              {syncResult.errors?.length > 0 && <div style={{ color: 'var(--accent-yellow)', fontSize: 12, marginTop: 4 }}>{syncResult.errors.length} errors</div>}
              <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 6 }}>
                Check Overview / Queries / Failures pages to see the data.
              </div>
            </div>
          )}
        </div>
      )}

      {loading ? <div className="loading">Loading collections...</div> : (
        <div style={{ display: 'grid', gridTemplateColumns: '320px 1fr', gap: 16 }}>

          {/* Sidebar: tenants tree */}
          <div className="card" style={{ maxHeight: 'calc(100vh - 180px)', overflowY: 'auto' }}>
            <div className="card-title" style={{ marginBottom: 12 }}>Tenants</div>
            {(collections?.tenants || []).map(t => (
              <div key={t.tenant_id} style={{ marginBottom: 8 }}>
                <div
                  onClick={() => setExpandedTenant(expandedTenant === t.tenant_id ? null : t.tenant_id)}
                  style={{ cursor: 'pointer', padding: '6px 8px', background: 'var(--bg-secondary)', borderRadius: 4, fontSize: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
                >
                  <div>
                    <strong>{t.tenant_id.replace(/_/g, '-')}</strong>
                    <div style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                      {t.rag_collections.length} bots · {t.total_entities} vectors
                    </div>
                  </div>
                  <button
                    className="btn btn-primary btn-sm"
                    style={{ fontSize: 10, padding: '3px 8px' }}
                    disabled={syncing}
                    onClick={(e) => { e.stopPropagation(); handleSync(t.tenant_id.replace(/_/g, '-')) }}
                    title="Sync all conversations for this tenant to the dashboard"
                  >
                    Sync
                  </button>
                </div>
                {expandedTenant === t.tenant_id && (
                  <div style={{ paddingLeft: 12, marginTop: 4 }}>
                    {t.rag_collections.map(c => (
                      <div
                        key={c.name}
                        onClick={() => handleSelectCollection(c.name)}
                        style={{
                          padding: '4px 8px', fontSize: 11, cursor: 'pointer', borderRadius: 4,
                          background: selectedCol === c.name ? 'var(--bg-hover)' : 'transparent',
                          color: selectedCol === c.name ? 'var(--accent-blue)' : 'var(--text-secondary)',
                          marginBottom: 2, display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                        }}
                      >
                        <span>🤖 {c.bot?.replace(/_/g, '-') || c.name.slice(0, 30)} <span style={{ color: 'var(--text-muted)' }}>({c.count})</span></span>
                        {c.bot && (
                          <button
                            className="btn btn-sm"
                            style={{ fontSize: 9, padding: '1px 6px' }}
                            disabled={syncing}
                            onClick={(e) => { e.stopPropagation(); handleSync(t.tenant_id.replace(/_/g, '-'), c.bot.replace(/_/g, '-')) }}
                          >
                            sync
                          </button>
                        )}
                      </div>
                    ))}
                    {t.conversations_collection && (
                      <div
                        onClick={() => handleSelectCollection(t.conversations_collection.name)}
                        style={{
                          padding: '4px 8px', fontSize: 11, cursor: 'pointer', borderRadius: 4,
                          color: 'var(--text-muted)',
                        }}
                      >
                        💬 conversations ({t.conversations_collection.count})
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}

            {(collections?.ungrouped || []).length > 0 && (
              <div style={{ marginTop: 16 }}>
                <div className="card-title" style={{ marginBottom: 8 }}>Ungrouped</div>
                {collections.ungrouped.map(c => (
                  <div
                    key={c.name}
                    onClick={() => handleSelectCollection(c.name)}
                    style={{
                      padding: '4px 8px', fontSize: 11, cursor: 'pointer', borderRadius: 4,
                      background: selectedCol === c.name ? 'var(--bg-hover)' : 'transparent',
                      color: 'var(--text-secondary)',
                    }}
                  >
                    {c.name} <span style={{ color: 'var(--text-muted)' }}>({c.count})</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Main: details + search */}
          <div>
            {!selectedCol ? (
              <div className="card">
                <div className="loading">Select a collection to explore</div>
              </div>
            ) : (
              <>
                {/* Schema */}
                <div className="card" style={{ marginBottom: 16 }}>
                  <div className="card-title" style={{ marginBottom: 12, wordBreak: 'break-all' }}>
                    {selectedCol}
                  </div>
                  {schema && (
                    <>
                      <div style={{ fontSize: 13, color: 'var(--text-muted)', marginBottom: 12 }}>
                        {schema.count} vectors · {schema.fields.length} fields
                      </div>
                      <div className="table-container">
                        <table>
                          <thead><tr><th>Field</th><th>Type</th><th>Params</th></tr></thead>
                          <tbody>
                            {schema.fields.map(f => (
                              <tr key={f.name}>
                                <td>{f.name}{f.is_primary && ' 🔑'}</td>
                                <td style={{ fontSize: 11, color: 'var(--text-muted)' }}>{f.dtype.replace('DataType.', '')}</td>
                                <td style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                                  {Object.entries(f.params).map(([k, v]) => `${k}=${v}`).join(', ')}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}
                </div>

                {/* Test Search */}
                <div className="card" style={{ marginBottom: 16 }}>
                  <div className="card-title" style={{ marginBottom: 12 }}>Test Search</div>
                  <form onSubmit={handleSearch} style={{ display: 'flex', gap: 8 }}>
                    <input
                      className="filter-input"
                      style={{ flex: 1 }}
                      placeholder="Enter a test query..."
                      value={query}
                      onChange={e => setQuery(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary" disabled={searching}>
                      {searching ? 'Searching...' : 'Search'}
                    </button>
                  </form>
                </div>

                {/* Results */}
                {searchResults && (
                  <div className="card">
                    <div className="card-title" style={{ marginBottom: 12 }}>Results</div>
                    {searchResults.error ? (
                      <div style={{ color: 'var(--accent-red)' }}>{searchResults.error}</div>
                    ) : (
                      (searchResults.hits || []).map((hit, idx) => (
                        <div key={idx} style={{ background: 'var(--bg-secondary)', padding: 12, borderRadius: 6, marginBottom: 8, fontSize: 13 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                            <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                              #{idx + 1} · {hit.source || 'no source'}
                            </span>
                            <span className="badge badge-success">score: {hit.score.toFixed(3)}</span>
                          </div>
                          <div style={{ wordBreak: 'break-word' }}>{hit.content}</div>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
