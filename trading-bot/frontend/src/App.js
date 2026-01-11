import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import './App.css';

const API_URL = 'http://localhost:8000';

// ==================================================
// Market Status Component - עם שעון חי
// ==================================================
function MarketStatus() {
  const [status, setStatus] = useState({});
  const [time, setTime] = useState('--:--:--');

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await axios.get(`${API_URL}/api/market-status`);
        setStatus(res.data);
        setTime(res.data.ny_time);
      } catch (err) {
        console.error('Error:', err);
      }
    };
    
    fetchStatus();
    const interval = setInterval(fetchStatus, 1000); // כל שנייה
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="market-status">
      <div className="market-status-header">
        <span className="market-status-text">{status.status || '...'}</span>
      </div>
      <div className="ny-clock">
        <span className="clock-label">🗽 New York</span>
        <span className="clock-time">{time}</span>
      </div>
      <div className="market-status-info">
        <div className="info-row">
          <span>תאריך:</span>
          <span>{status.ny_date} ({status.day_of_week})</span>
        </div>
        <div className="info-row">
          <span>סוג פקודה:</span>
          <span className={`order-type ${status.order_type?.toLowerCase()}`}>
            {status.order_type || '--'}
          </span>
        </div>
      </div>
    </div>
  );
}

// ==================================================
// Positions Component - פוזיציות חיות
// ==================================================
function PositionsPanel({ onSell, onUpdateStop, onViewChart }) {
  const [positions, setPositions] = useState([]);

  const fetchPositions = async () => {
    try {
      const res = await axios.get(`${API_URL}/api/trade/positions`);
      setPositions(res.data.positions || []);
    } catch (err) {
      console.error('Error fetching positions:', err);
    }
  };

  useEffect(() => {
    fetchPositions();
    const interval = setInterval(fetchPositions, 2000); // כל 2 שניות
    return () => clearInterval(interval);
  }, []);

  if (positions.length === 0) {
    return <div className="empty-state">אין פוזיציות פתוחות</div>;
  }

  return (
    <div className="positions-list">
      {positions.map((pos, idx) => (
        <div key={idx} className="position-item">
          <div className="position-header">
            <span className="position-symbol" onClick={() => onViewChart(pos.symbol)}>
              📈 {pos.symbol}
            </span>
            <span className={`position-pnl ${pos.pnl >= 0 ? 'positive' : 'negative'}`}>
              {pos.pnl >= 0 ? '+' : ''}{pos.pnl_percent?.toFixed(2)}%
              <span className="pnl-dollars"> (${pos.pnl?.toFixed(2)})</span>
            </span>
          </div>
          
          <div className="position-prices">
            <div className="price-item">
              <span className="price-label">כניסה</span>
              <span className="price-value">${pos.entry_price?.toFixed(2)}</span>
            </div>
            <div className="price-item current">
              <span className="price-label">נוכחי</span>
              <span className="price-value">${pos.current_price?.toFixed(2)}</span>
            </div>
            <div className="price-item">
              <span className="price-label">שיא</span>
              <span className="price-value">${pos.highest_price?.toFixed(2)}</span>
            </div>
          </div>
          
          <div className="position-stop">
            <span 
              className="stop-value clickable" 
              onClick={() => onUpdateStop(pos.symbol, pos.stop_loss)}
            >
              🛑 Stop: ${pos.stop_loss?.toFixed(2)} ({pos.stop_type}) ✏️
            </span>
          </div>
          
          <div className="position-footer">
            <span className="shares-info">{pos.shares} מניות</span>
            <button className="btn btn-small btn-danger" onClick={() => onSell(pos.symbol)}>
              מכור
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

// ==================================================
// Trade History Component
// ==================================================
function TradeHistory() {
  const [history, setHistory] = useState({ closed_trades: [], today_pnl: 0 });

  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const res = await axios.get(`${API_URL}/api/trades/history`);
        setHistory(res.data);
      } catch (err) {
        console.error('Error:', err);
      }
    };
    fetchHistory();
    const interval = setInterval(fetchHistory, 5000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="trade-history">
      <div className="trade-summary">
        <div className="summary-item">
          <span>עסקאות היום:</span>
          <span>{history.today_trades || 0}</span>
        </div>
        <div className="summary-item">
          <span>P&L היום:</span>
          <span className={history.today_pnl >= 0 ? 'positive' : 'negative'}>
            ${history.today_pnl?.toFixed(2) || '0.00'}
          </span>
        </div>
      </div>

      <div className="trades-list">
        {history.closed_trades?.length === 0 ? (
          <div className="empty-trades">אין עסקאות סגורות</div>
        ) : (
          history.closed_trades?.slice(-10).reverse().map((trade, idx) => (
            <div key={idx} className="trade-item">
              <div className="trade-main">
                <span className="trade-symbol">{trade.symbol}</span>
                <span className={`trade-pnl ${trade.pnl >= 0 ? 'positive' : 'negative'}`}>
                  {trade.pnl >= 0 ? '+' : ''}${trade.pnl?.toFixed(2)}
                </span>
              </div>
              <div className="trade-details">
                <span>קנייה: ${trade.entry_price?.toFixed(2)}</span>
                <span>מכירה: ${trade.exit_price?.toFixed(2)}</span>
                <span>{trade.reason}</span>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

// ==================================================
// Activity Log Component
// ==================================================
function ActivityLog() {
  const [logs, setLogs] = useState([]);

  useEffect(() => {
    const fetchLogs = async () => {
      try {
        const res = await axios.get(`${API_URL}/api/logs`);
        setLogs(res.data.logs || []);
      } catch (err) {
        console.error('Error:', err);
      }
    };
    fetchLogs();
    const interval = setInterval(fetchLogs, 3000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="activity-log">
      {logs.length === 0 ? (
        <div className="empty-logs">אין פעילות</div>
      ) : (
        logs.slice().reverse().slice(0, 15).map((log, idx) => (
          <div key={idx} className={`log-entry ${log.level}`}>
            <span className="log-time">{log.time}</span>
            <span className="log-message">{log.message}</span>
          </div>
        ))
      )}
    </div>
  );
}

// ==================================================
// Trade Modal Component
// ==================================================
function TradeModal({ onClose, onSuccess }) {
  const [form, setForm] = useState({
    symbol: '',
    shares: '',
    price: '',
    stopType: 'trailing',
    stopPercent: '5'
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const executeBuy = async () => {
    if (!form.symbol || !form.shares) {
      setError('נא למלא סימול וכמות');
      return;
    }

    setLoading(true);
    setError('');

    try {
      const params = new URLSearchParams({
        symbol: form.symbol.toUpperCase(),
        shares: form.shares,
        stop_type: form.stopType,
        stop_percent: form.stopPercent
      });
      
      if (form.price) {
        params.append('limit_price', form.price);
      }

      const res = await axios.post(`${API_URL}/api/trade/buy?${params}`);

      if (res.data.success) {
        onSuccess();
        onClose();
      } else {
        setError(res.data.error || 'שגיאה בקנייה');
      }
    } catch (err) {
      setError('שגיאה בביצוע הפעולה');
    }
    setLoading(false);
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-content trade-modal" onClick={e => e.stopPropagation()}>
        <div className="modal-header">
          <h3>💹 מסחר ידני - קנייה</h3>
          <button onClick={onClose}>✕</button>
        </div>

        {error && <div className="modal-error">{error}</div>}

        <div className="trade-form">
          <div className="form-group">
            <label>סימול מניה *</label>
            <input
              type="text"
              placeholder="AAPL"
              value={form.symbol}
              onChange={e => setForm({...form, symbol: e.target.value.toUpperCase()})}
              autoFocus
            />
          </div>

          <div className="form-group">
            <label>כמות מניות *</label>
            <input
              type="number"
              placeholder="100"
              value={form.shares}
              onChange={e => setForm({...form, shares: e.target.value})}
            />
          </div>

          <div className="form-group">
            <label>מחיר Limit (אופציונלי)</label>
            <input
              type="number"
              step="0.01"
              placeholder="ריק = Market Order"
              value={form.price}
              onChange={e => setForm({...form, price: e.target.value})}
            />
          </div>

          <div className="form-row">
            <div className="form-group half">
              <label>סוג סטופ</label>
              <select 
                value={form.stopType} 
                onChange={e => setForm({...form, stopType: e.target.value})}
              >
                <option value="trailing">נגרר (Trailing)</option>
                <option value="fixed">קבוע (Fixed)</option>
              </select>
            </div>

            <div className="form-group half">
              <label>אחוז סטופ %</label>
              <input
                type="number"
                step="0.5"
                value={form.stopPercent}
                onChange={e => setForm({...form, stopPercent: e.target.value})}
              />
            </div>
          </div>

          <div className="form-info">
            {form.stopType === 'trailing' 
              ? '📈 סטופ נגרר: עוקב אחרי המחיר כשהוא עולה'
              : '📍 סטופ קבוע: נשאר במקום קבוע'}
          </div>

          <div className="form-actions">
            <button
              className="btn btn-success btn-large"
              onClick={executeBuy}
              disabled={loading || !form.symbol || !form.shares}
            >
              {loading ? '⏳ מבצע...' : '🟢 קנה'}
            </button>
            <button className="btn btn-secondary" onClick={onClose}>
              ביטול
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ==================================================
// Chart Modal Component
// ==================================================
function ChartModal({ symbol, onClose }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchChart = async () => {
      try {
        const res = await axios.get(`${API_URL}/api/chart/${symbol}`);
        setData(res.data);
      } catch (err) {
        console.error('Error:', err);
      }
      setLoading(false);
    };
    fetchChart();
  }, [symbol]);

  if (loading) {
    return (
      <div className="modal-overlay" onClick={onClose}>
        <div className="modal-content" onClick={e => e.stopPropagation()}>
          <div className="chart-loading">⏳ טוען גרף...</div>
        </div>
      </div>
    );
  }

  const candles = data?.candles?.slice(-50) || [];
  const minPrice = Math.min(...candles.map(c => c.low));
  const maxPrice = Math.max(...candles.map(c => c.high));
  const range = maxPrice - minPrice || 1;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-content chart-modal" onClick={e => e.stopPropagation()}>
        <div className="modal-header">
          <h3>📊 {symbol} - ${data?.last_price}</h3>
          <button onClick={onClose}>✕</button>
        </div>

        <div className="chart-container">
          <div className="chart-candles">
            {candles.map((c, i) => {
              const isGreen = c.close >= c.open;
              const top = ((maxPrice - Math.max(c.open, c.close)) / range) * 100;
              const height = (Math.abs(c.close - c.open) / range) * 100;
              const wickTop = ((maxPrice - c.high) / range) * 100;
              const wickHeight = ((c.high - c.low) / range) * 100;

              return (
                <div key={i} className="candle">
                  <div className="wick" style={{ top: `${wickTop}%`, height: `${wickHeight}%` }} />
                  <div 
                    className={`body ${isGreen ? 'green' : 'red'}`}
                    style={{ top: `${top}%`, height: `${Math.max(height, 0.5)}%` }}
                  />
                </div>
              );
            })}
          </div>
          <div className="chart-axis">
            <span>${maxPrice.toFixed(2)}</span>
            <span>${((maxPrice + minPrice) / 2).toFixed(2)}</span>
            <span>${minPrice.toFixed(2)}</span>
          </div>
        </div>

        {data?.position && (
          <div className="chart-position">
            <span>כניסה: ${data.position.entry_price}</span>
            <span>סטופ: ${data.position.stop_loss}</span>
            <span>שיא: ${data.position.highest_price}</span>
          </div>
        )}
      </div>
    </div>
  );
}

// ==================================================
// Main App Component
// ==================================================
function App() {
  const [connected, setConnected] = useState(false);
  const [botRunning, setBotRunning] = useState(false);
  const [account, setAccount] = useState({});
  const [botStatus, setBotStatus] = useState({});
  const [watchlist, setWatchlist] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [newSymbol, setNewSymbol] = useState('');
  
  const [showTradeModal, setShowTradeModal] = useState(false);
  const [showChartModal, setShowChartModal] = useState(null);

  const fetchData = useCallback(async () => {
    try {
      const ibRes = await axios.get(`${API_URL}/test/ib/status`);
      setConnected(ibRes.data.connected);

      if (ibRes.data.connected) {
        const [accRes, botRes, watchRes] = await Promise.all([
          axios.get(`${API_URL}/test/ib/account`),
          axios.get(`${API_URL}/api/bot/status`),
          axios.get(`${API_URL}/api/watchlist`)
        ]);

        setAccount(accRes.data);
        setBotStatus(botRes.data);
        setBotRunning(botRes.data.running || false);
        setWatchlist(watchRes.data.watchlist || []);
      }
    } catch (err) {
      console.error('Error:', err);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 5000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const connectIB = async () => {
    setLoading(true);
    try {
      const res = await axios.post(`${API_URL}/test/ib/connect`);
      setConnected(res.data.success);
    } catch (err) {
      setError('שגיאה בהתחברות');
    }
    setLoading(false);
  };

  const startBot = async () => {
    setLoading(true);
    await axios.post(`${API_URL}/api/bot/start`);
    setBotRunning(true);
    setLoading(false);
  };

  const stopBot = async () => {
    setLoading(true);
    await axios.post(`${API_URL}/api/bot/stop`);
    setBotRunning(false);
    setLoading(false);
  };

  const sellPosition = async (symbol) => {
    if (!window.confirm(`למכור את ${symbol}?`)) return;
    try {
      await axios.post(`${API_URL}/api/trade/sell?symbol=${symbol}`);
      fetchData();
    } catch (err) {
      setError('שגיאה במכירה');
    }
  };

  const updateStop = async (symbol, currentStop) => {
    const newStop = prompt(`הכנס סטופ חדש ל-${symbol}:`, currentStop);
    if (!newStop) return;
    try {
      await axios.put(`${API_URL}/api/trade/update-stop/${symbol}?new_stop=${newStop}`);
      fetchData();
    } catch (err) {
      setError('שגיאה בעדכון');
    }
  };

  const closeAll = async () => {
    if (!window.confirm('לסגור את כל הפוזיציות?')) return;
    try {
      await axios.post(`${API_URL}/api/trade/close-all`);
      fetchData();
    } catch (err) {
      setError('שגיאה');
    }
  };

  const addToWatchlist = async () => {
    if (!newSymbol.trim()) return;
    await axios.post(`${API_URL}/api/watchlist/add?symbol=${newSymbol}`);
    setNewSymbol('');
    fetchData();
  };

  const removeFromWatchlist = async (symbol) => {
    await axios.delete(`${API_URL}/api/watchlist/${symbol}`);
    fetchData();
  };

  const positionsCount = botStatus.positions?.length || 0;

  return (
    <div className="app">
      <header className="header">
        <div className="header-title">
          <h1>🤖 Trading Bot</h1>
          <span className="version">v1.0</span>
        </div>
        <div className="header-status">
          <span className={`status-badge ${connected ? 'connected' : 'disconnected'}`}>
            {connected ? '🟢 IB Connected' : '🔴 Disconnected'}
          </span>
          <span className={`status-badge ${botRunning ? 'running' : 'stopped'}`}>
            {botRunning ? '▶️ Running' : '⏹️ Stopped'}
          </span>
        </div>
      </header>

      {error && (
        <div className="error-banner">
          ⚠️ {error}
          <button onClick={() => setError(null)}>✕</button>
        </div>
      )}

      <main className="main-content">
        <div className="main-grid">
          
          {/* Control Panel */}
          <div className="card">
            <h2>🎛️ לוח בקרה</h2>
            <div className="control-buttons">
              {!connected ? (
                <button className="btn btn-primary btn-large" onClick={connectIB} disabled={loading}>
                  {loading ? '⏳ מתחבר...' : '🔌 התחבר ל-IB'}
                </button>
              ) : (
                <>
                  {!botRunning ? (
                    <button className="btn btn-success btn-large" onClick={startBot} disabled={loading}>
                      ▶️ הפעל בוט
                    </button>
                  ) : (
                    <button className="btn btn-danger btn-large" onClick={stopBot} disabled={loading}>
                      ⏹️ עצור בוט
                    </button>
                  )}
                  <button className="btn btn-primary" onClick={() => setShowTradeModal(true)}>
                    💹 מסחר ידני
                  </button>
                  {positionsCount > 0 && (
                    <button className="btn btn-warning" onClick={closeAll}>
                      📦 סגור הכל ({positionsCount})
                    </button>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Market Status */}
          <div className="card">
            <h2>🕐 סטטוס שוק</h2>
            <MarketStatus />
          </div>

          {/* Account */}
          <div className="card">
            <h2>💰 חשבון</h2>
            <div className="account-info">
              <div className="account-row highlight">
                <span>שווי נקי:</span>
                <span className="account-value">${account.net_liquidation?.toLocaleString() || 0}</span>
              </div>
              <div className="account-row">
                <span>מזומן:</span>
                <span>${account.cash_balance?.toLocaleString() || 0}</span>
              </div>
              <div className="account-row">
                <span>כוח קנייה:</span>
                <span>${account.buying_power?.toLocaleString() || 0}</span>
              </div>
              <div className="account-divider" />
              <div className="account-row">
                <span>P&L יומי:</span>
                <span className={account.daily_pnl >= 0 ? 'positive' : 'negative'}>
                  ${account.daily_pnl?.toFixed(2) || 0}
                </span>
              </div>
              <div className="account-row">
                <span>P&L לא ממומש:</span>
                <span className={account.unrealized_pnl >= 0 ? 'positive' : 'negative'}>
                  ${account.unrealized_pnl?.toFixed(2) || 0}
                </span>
              </div>
            </div>
          </div>

          {/* Positions */}
          <div className="card">
            <h2>📊 פוזיציות פתוחות ({positionsCount})</h2>
            <PositionsPanel
              onSell={sellPosition}
              onUpdateStop={updateStop}
              onViewChart={setShowChartModal}
            />
          </div>

          {/* Watchlist */}
          <div className="card">
            <h2>👁️ מניות במעקב ({watchlist.length})</h2>
            <p className="card-subtitle">מניות שהבוט עוקב אחריהן ומחפש אותות כניסה</p>
            <div className="watchlist-add">
              <input
                type="text"
                placeholder="הוסף סימול..."
                value={newSymbol}
                onChange={e => setNewSymbol(e.target.value.toUpperCase())}
                onKeyPress={e => e.key === 'Enter' && addToWatchlist()}
              />
              <button className="btn btn-small" onClick={addToWatchlist}>+</button>
            </div>
            <div className="watchlist-items">
              {watchlist.slice(0, 10).map((item, i) => (
                <div key={i} className="watchlist-item">
                  <span className="watchlist-symbol" onClick={() => setShowChartModal(item.symbol)}>
                    {item.symbol}
                  </span>
                  <span className="watchlist-source">{item.source}</span>
                  <button className="btn-remove" onClick={() => removeFromWatchlist(item.symbol)}>✕</button>
                </div>
              ))}
            </div>
          </div>

          {/* Trade History */}
          <div className="card">
            <h2>📜 היסטוריית עסקאות</h2>
            <TradeHistory />
          </div>

          {/* Activity Log */}
          <div className="card">
            <h2>📋 לוג פעילות</h2>
            <ActivityLog />
          </div>

        </div>
      </main>

      {/* Modals */}
      {showTradeModal && (
        <TradeModal 
          onClose={() => setShowTradeModal(false)} 
          onSuccess={fetchData}
        />
      )}

      {showChartModal && (
        <ChartModal 
          symbol={showChartModal} 
          onClose={() => setShowChartModal(null)}
        />
      )}

      <footer className="footer">
        Trading Bot v1.0 | Paper Trading | Cycle #{botStatus.cycle_count || 0}
      </footer>
    </div>
  );
}

export default App;