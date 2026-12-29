/**
 * Rice Yield Forecasting Application
 * Main application shell with sidebar + map layout
 */
import React, { useState, useCallback, useRef } from 'react';
import MapSelector from './components/MapSelector';
import ResultPanel from './components/ResultPanel';
import NDVIChart from './components/NDVIChart';
import WeatherPanel from './components/WeatherPanel';
import SoilPanel from './components/SoilPanel';
import { predictYield } from './services/api';
import { canPredict, fieldCenter } from './predictionValidation';
import './App.css';

const TABS = [
  { id: 'result', label: 'Prediction', icon: '🌾' },
  { id: 'ndvi', label: 'Vegetation', icon: '📈' },
  { id: 'weather', label: 'Weather', icon: '🌦️' },
  { id: 'soil', label: 'Soil', icon: '🌱' },
];

// Default season: kharif rice season (Jun–Nov)
const getDefaultDates = () => {
  const now = new Date();
  const year = now.getMonth() >= 5 ? now.getFullYear() : now.getFullYear() - 1;
  return {
    start: `${year}-06-01`,
    end: `${year}-11-15`,
  };
};

export default function App() {
  const defaults = getDefaultDates();
  const [selectedLocation, setSelectedLocation] = useState(null);
  const [startDate, setStartDate] = useState(defaults.start);
  const [endDate, setEndDate] = useState(defaults.end);
  const [activeTab, setActiveTab] = useState('result');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [mode, setMode] = useState('demo');
  const [field, setField] = useState([]);
  const [drawing, setDrawing] = useState(false);
  const [riceConfirmed, setRiceConfirmed] = useState(false);
  const requestId = useRef(0);
  const invalidate = () => { requestId.current += 1; setResult(null); setError(null); setLoading(false); };
  const addVertex = (vertex) => {
    invalidate();
    setRiceConfirmed(false);
    setField(prev => prev.length < 100 ? [...prev, vertex] : prev);
  };
  const finishField = () => {
    if (field.length < 3) return;
    setDrawing(false);
    setSelectedLocation(fieldCenter(field));
    invalidate();
  };

  const handleLocationSelect = useCallback((loc) => {
    requestId.current += 1;
    setSelectedLocation(loc);
    setField([]);
    setRiceConfirmed(false);
    setResult(null);
    setError(null);
    setLoading(false);
  }, []);

  const handlePredict = async () => {
    if (!canPredict({ loading, drawing, location: selectedLocation, start: startDate, end: endDate, mode, field, riceConfirmed })) return;

    const id = ++requestId.current;
    setLoading(true);
    setError(null);
    setResult(null);
    setActiveTab('result');

    try {
      const data = await predictYield({
        latitude: selectedLocation.lat,
        longitude: selectedLocation.lon,
        start_date: startDate,
        end_date: endDate,
        mode,
        field: field.length >= 3 ? field : null,
        rice_confirmed: riceConfirmed,
      });
      if (id === requestId.current) setResult(data);
    } catch (err) {
      const msg = err?.response?.data?.detail || err.message || 'Unknown error occurred';
      if (id === requestId.current) setError(typeof msg === "string" ? msg : "Please check the input fields.");
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  };

  const seasonDays = startDate && endDate
    ? Math.round((new Date(endDate) - new Date(startDate)) / (1000 * 60 * 60 * 24))
    : 0;

  return (
    <div className="app">
      {/* ─── Header ─────────────────────────────────────── */}
      <header className="app-header">
        <div className="header-brand">
          <span className="brand-icon">🌾</span>
          <div>
            <h1 className="brand-title">Rice Yield Forecasting</h1>
            <p className="brand-subtitle">Satellite · Regression · Research Prototype</p>
          </div>
        </div>
        <div className="header-badges">
          <span className="tech-badge">🛰️ GEE</span>
          <span className="tech-badge">🧠 Deep Learning</span>
          <span className="tech-badge">🌱 SoilGrids</span>
          <span className="tech-badge">🌦️ Open-Meteo</span>
        </div>
      </header>

      {/* ─── Main Layout ─────────────────────────────────── */}
      <main className="app-main">
        {/* Left: Map + Controls */}
        <section className="map-section">
          <div className="section-card map-card">
            <div className="card-header">
              <span className="card-icon">🗺️</span>
              <h2 className="card-title">Select Field Location</h2>
              {selectedLocation && (
                <span className="location-chip">
                  {selectedLocation.lat.toFixed(3)}°N, {selectedLocation.lon.toFixed(3)}°E
                </span>
              )}
            </div>
            <MapSelector
              selectedLocation={selectedLocation}
              onLocationSelect={handleLocationSelect}
              drawing={drawing}
              onVertex={addVertex}
              field={field}
            />
          </div>

          {/* Controls Panel */}
          <div className="section-card controls-card">
            <div className="card-header">
              <span className="card-icon">📅</span>
              <h2 className="card-title">Growing Season</h2>
              {seasonDays > 0 && (
                <span className="season-chip">{seasonDays} days</span>
              )}
            </div>

            <div className="control-group">
              <label className="control-label" htmlFor="data-mode">Data mode</label>
              <select className="date-input" id="data-mode" value={mode} onChange={e => {
                invalidate(); setMode(e.target.value);
              }}>
                <option value="demo">Demo — simulated data</option>
                <option value="observed">Observed historical inputs</option>
              </select>
              <p className="predict-hint">{mode === 'demo' ? 'Demonstration only; no live services required.' : 'Requires working data services, completed season, and rice field boundary. Yield requires a measured field model. Otherwise only field observations are shown.'}</p>
              <div className="season-presets">
                <button className="preset-btn" disabled={drawing} onClick={() => { invalidate(); setField([]); setRiceConfirmed(false); setDrawing(true); }}>Draw field</button>
                <button className="preset-btn" disabled={!drawing || field.length < 3} onClick={finishField}>Finish ({field.length} points)</button>
                <button className="preset-btn" onClick={() => { invalidate(); setDrawing(false); setField([]); setRiceConfirmed(false); }}>Clear boundary</button>
              </div>
              {field.length >= 3 && !drawing && <label className="control-label"><input type="checkbox" checked={riceConfirmed} onChange={e => { invalidate(); setRiceConfirmed(e.target.checked); }} /> I confirm this is a rice field.</label>}
            </div>
            <div className="controls-grid">
              <div className="control-group">
                <label className="control-label">Season Start</label>
                <input
                  type="date"
                  id="start-date"
                  value={startDate}
                  onChange={(e) => { invalidate(); setStartDate(e.target.value); }}
                  className="date-input"
                  max={endDate}
                />
              </div>
              <div className="control-group">
                <label className="control-label">Season End</label>
                <input
                  type="date"
                  id="end-date"
                  value={endDate}
                  onChange={(e) => { invalidate(); setEndDate(e.target.value); }}
                  className="date-input"
                  min={startDate}
                />
              </div>
            </div>

            {/* Quick Season Presets */}
            <div className="season-presets">
              <span className="presets-label">Quick Presets:</span>
              {[
                { label: 'Kharif 2024', start: '2024-06-01', end: '2024-11-15' },
                { label: 'Rabi 2024', start: '2024-11-01', end: '2025-04-15' },
                { label: 'Kharif 2023', start: '2023-06-01', end: '2023-11-15' },
              ].map((p) => (
                <button
                  key={p.label}
                  onClick={() => { invalidate(); setStartDate(p.start); setEndDate(p.end); }}
                  className="preset-btn"
                >
                  {p.label}
                </button>
              ))}
            </div>

            <button
              id="predict-btn"
              onClick={handlePredict}
              disabled={!canPredict({ loading, drawing, location: selectedLocation, start: startDate, end: endDate, mode, field, riceConfirmed })}
              className={`predict-btn ${loading ? 'loading' : ''} ${!selectedLocation ? 'disabled' : ''}`}
            >
              {loading ? (
                <>
                  <span className="btn-spinner" />
                  Analyzing…
                </>
              ) : (
                <>
                  <span>🚀</span>
                  {mode === "observed" ? "Load field observations" : "Predict Rice Yield"}
                </>
              )}
            </button>

            {!selectedLocation && (
              <p className="predict-hint">👆 Click a location on the map to enable prediction</p>
            )}
          </div>
        </section>

        {/* Right: Results Panel */}
        <section className="results-section">
          {/* Tab Navigation */}
          <div className="tabs-nav">
            {TABS.map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`tab-btn ${activeTab === tab.id ? 'active' : ''}`}
              >
                <span>{tab.icon}</span>
                <span>{tab.label}</span>
                {tab.id !== 'result' && result && (
                  <span className="tab-dot" />
                )}
              </button>
            ))}
          </div>

          {/* Tab Content */}
          <div className="section-card results-card">
            {activeTab === 'result' && (
              <ResultPanel result={result} loading={loading} error={error} />
            )}

            {activeTab === 'ndvi' && (
              <div className="tab-content">
                <div className="card-header">
                  <span className="card-icon">📈</span>
                  <h2 className="card-title">Vegetation Index Time Series</h2>
                </div>
                <p className="tab-description">
                  Vegetation indices over the selected season. Source: {result?.data_sources?.vegetation || "not loaded"}.
                </p>
                <NDVIChart timeSeries={result?.ndvi_time_series} />
              </div>
            )}

            {activeTab === 'weather' && (
              <div className="tab-content">
                <div className="card-header">
                  <span className="card-icon">🌦️</span>
                  <h2 className="card-title">Growing Season Weather</h2>
                </div>
                <p className="tab-description">
                  Weather for the selected season. Source: {result?.data_sources?.weather || "not loaded"}.
                </p>
                <WeatherPanel weather={result?.weather_summary} />
              </div>
            )}

            {activeTab === 'soil' && (
              <div className="tab-content">
                <div className="card-header">
                  <span className="card-icon">🌱</span>
                  <h2 className="card-title">Soil Properties</h2>
                </div>
                <p className="tab-description">
                  Soil properties at 0–30 cm depth. Source: {result?.data_sources?.soil || "not loaded"}.
                </p>
                <SoilPanel soil={result?.soil_summary} />
              </div>
            )}
          </div>
        </section>
      </main>

      {/* ─── Footer ─────────────────────────────────────── */}
      <footer className="app-footer">
        <span>Rice Yield Forecasting System • Deep Learning + Remote Sensing</span>
        <span>Data: Sentinel-2 GEE · Open-Meteo · SoilGrids ISRIC</span>
      </footer>
    </div>
  );
}
