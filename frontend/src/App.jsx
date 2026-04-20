import React from 'react'
import { Routes, Route, NavLink } from 'react-router-dom'
import { BarChart3, AlertTriangle, GitCompare, Search, Activity, Settings, Database } from 'lucide-react'
import Overview from './pages/Overview'
import Queries from './pages/Queries'
import Failures from './pages/Failures'
import Compare from './pages/Compare'
import Alerts from './pages/Alerts'
import Explorer from './pages/Explorer'

export default function App() {
  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-logo">
          <h1>RAG Eval</h1>
          <span>Observability Dashboard</span>
        </div>
        <nav className="sidebar-nav">
          <NavLink to="/" end className={({ isActive }) => isActive ? 'active' : ''}>
            <Activity size={18} /> Overview
          </NavLink>
          <NavLink to="/queries" className={({ isActive }) => isActive ? 'active' : ''}>
            <Search size={18} /> Queries
          </NavLink>
          <NavLink to="/failures" className={({ isActive }) => isActive ? 'active' : ''}>
            <AlertTriangle size={18} /> Failures
          </NavLink>
          <NavLink to="/compare" className={({ isActive }) => isActive ? 'active' : ''}>
            <GitCompare size={18} /> Compare
          </NavLink>
          <NavLink to="/alerts" className={({ isActive }) => isActive ? 'active' : ''}>
            <BarChart3 size={18} /> Alerts
          </NavLink>
          <NavLink to="/explorer" className={({ isActive }) => isActive ? 'active' : ''}>
            <Database size={18} /> Explorer
          </NavLink>
        </nav>
      </aside>
      <main className="main-content">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/queries" element={<Queries />} />
          <Route path="/failures" element={<Failures />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/alerts" element={<Alerts />} />
          <Route path="/explorer" element={<Explorer />} />
        </Routes>
      </main>
    </div>
  )
}
