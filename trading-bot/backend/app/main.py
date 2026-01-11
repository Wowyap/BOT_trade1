"""
Trading Bot - Main Application
==============================
נקודת הכניסה הראשית לאפליקציה.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import logging
import sys
from datetime import datetime
from typing import Optional
import pytz

from app.config import settings

# ==================================================
# הגדרת לוגים
# ==================================================

class ColoredFormatter(logging.Formatter):
    COLORS = {
        'DEBUG': '\033[36m',
        'INFO': '\033[32m',
        'WARNING': '\033[33m',
        'ERROR': '\033[31m',
        'CRITICAL': '\033[35m',
    }
    RESET = '\033[0m'
    
    def format(self, record):
        color = self.COLORS.get(record.levelname, self.RESET)
        time_str = datetime.now().strftime('%H:%M:%S')
        module = record.name.split('.')[-1][:15]
        message = record.getMessage()
        return f"{color}[{time_str}] [{record.levelname[0]}] [{module:15}]{self.RESET} {message}"


def setup_logging():
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.handlers = []
    
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(ColoredFormatter())
    root_logger.addHandler(console_handler)
    
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    logging.getLogger('ib_insync.wrapper').setLevel(logging.WARNING)
    logging.getLogger('ib_insync.client').setLevel(logging.INFO)
    logging.getLogger('uvicorn.access').setLevel(logging.WARNING)


setup_logging()
logger = logging.getLogger(__name__)

NY_TZ = pytz.timezone('America/New_York')

# ==================================================
# מאגר לוגים גלובלי
# ==================================================
activity_logs = []
MAX_LOGS = 100

def add_log(message: str, level: str = "info"):
    """מוסיף לוג לרשימה."""
    global activity_logs
    activity_logs.append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "message": message,
        "level": level
    })
    if len(activity_logs) > MAX_LOGS:
        activity_logs = activity_logs[-MAX_LOGS:]
    logger.info(message)

# ==================================================
# יצירת האפליקציה
# ==================================================

app = FastAPI(
    title="Trading Bot API",
    description="Penny Stock Momentum Trading Bot",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    logger.info("=" * 50)
    logger.info("🚀 TRADING BOT STARTED")
    logger.info("=" * 50)
    add_log("🚀 Trading Bot Started", "success")


@app.get("/")
async def root():
    return {"status": "running", "name": "Trading Bot API", "version": "1.0.0"}


@app.get("/health")
async def health():
    return {"status": "healthy"}


# ==================================================
# IB Connection
# ==================================================
# ==================================================
# IB Connection
# ==================================================

@app.post("/test/ib/connect")
async def connect_ib():
    """מתחבר ל-IB Gateway."""
    from app.core.ib_connector import ib_connector
    try:
        success = await ib_connector.connect()
        if success:
            add_log("✅ Connected to IB Gateway", "success")
        else:
            add_log("❌ Failed to connect to IB", "error")
        return {"success": success}
    except Exception as e:
        logger.error(f"Connection error: {e}")
        add_log(f"❌ Connection error: {e}", "error")
        return {"success": False, "error": str(e)}


@app.get("/test/ib/status")
async def ib_status():
    """בודק סטטוס חיבור ל-IB."""
    from app.core.ib_connector import ib_connector
    return {"connected": ib_connector.is_connected()}


@app.get("/test/ib/account")
async def get_account():
    """מחזיר מידע מלא על החשבון."""
    from app.core.ib_connector import ib_connector
    
    if not ib_connector.is_connected():
        return {"error": "Not connected"}
    
    try:
        account_values = ib_connector.ib.accountValues()
        
        data = {
            "cash_balance": 0,
            "net_liquidation": 0,
            "total_cash": 0,
            "buying_power": 0,
            "unrealized_pnl": 0,
            "realized_pnl": 0,
            "daily_pnl": 0,
            "excess_liquidity": 0,
        }
        
        # לוג של כל השדות לבדיקה
        all_tags = {}
        
        for av in account_values:
            # שומר את כל השדות
            key = f"{av.tag}_{av.currency}"
            all_tags[key] = av.value
            
            if av.currency == "USD" or av.currency == "BASE" or av.currency == "":
                try:
                    value = float(av.value)
                except:
                    continue
                
                tag_lower = av.tag.lower()
                
                if av.tag == "CashBalance":
                    data["cash_balance"] = value
                elif av.tag == "NetLiquidation":
                    data["net_liquidation"] = value
                elif av.tag == "TotalCashValue":
                    data["total_cash"] = value
                elif av.tag == "BuyingPower":
                    data["buying_power"] = value
                elif av.tag == "UnrealizedPnL":
                    data["unrealized_pnl"] = value
                elif av.tag == "RealizedPnL":
                    data["realized_pnl"] = value
                elif "dailypnl" in tag_lower or "daily" in tag_lower and "pnl" in tag_lower:
                    data["daily_pnl"] = value
                elif av.tag == "ExcessLiquidity":
                    data["excess_liquidity"] = value
        
        # מחפש שדות עם PnL בשם
        pnl_fields = {k: v for k, v in all_tags.items() if 'pnl' in k.lower() or 'PnL' in k}
        
        data["balance"] = data["net_liquidation"]
        data["pnl_fields_found"] = pnl_fields  # להצגה בדיבוג
        
        logger.info(f"PnL fields from IB: {pnl_fields}")
        
        return data
        
    except Exception as e:
        logger.error(f"Error getting account: {e}")
        return {"error": str(e)}


@app.get("/test/ib/price/{symbol}")
async def get_price(symbol: str):
    from app.core.ib_connector import ib_connector
    if not ib_connector.is_connected():
        return {"symbol": symbol, "price": None, "error": "Not connected"}
    price = await ib_connector.get_stock_price(symbol.upper())
    return {"symbol": symbol.upper(), "price": price}



@app.get("/test/ib/positions")
async def get_ib_positions():
    """מחזיר פוזיציות ישירות מ-IB."""
    from app.core.ib_connector import ib_connector
    
    if not ib_connector.is_connected():
        return {"error": "Not connected", "positions": []}
    
    try:
        positions = []
        for pos in ib_connector.ib.positions():
            positions.append({
                "symbol": pos.contract.symbol,
                "shares": float(pos.position),
                "avg_cost": float(pos.avgCost),
                "value": float(pos.position * pos.avgCost)
            })
        return {"positions": positions}
    except Exception as e:
        return {"error": str(e), "positions": []}
@app.post("/api/trade/sync")
async def sync_positions():
    """מסנכרן פוזיציות מ-IB ל-Position Manager - עוקף בדיקת שעות."""
    from app.core.ib_connector import ib_connector
    from app.trading.position_manager import position_manager, Position
    from datetime import datetime
    
    if not ib_connector.is_connected():
        return {"success": False, "error": "Not connected"}
    
    try:
        synced = []
        ib_positions = list(ib_connector.ib.positions())
        
        logger.info(f"Found {len(ib_positions)} positions in IB")
        
        for pos in ib_positions:
            symbol = pos.contract.symbol
            shares = int(pos.position)
            avg_cost = float(pos.avgCost)
            
            if shares > 0 and symbol not in position_manager.positions:
                stop_loss = avg_cost * (1 - settings.default_stop_loss / 100)
                
                # יוצרים Position ישירות ומוסיפים ל-dictionary - עוקף את כל הבדיקות
                new_position = Position(
                    symbol=symbol,
                    shares=shares,
                    entry_price=avg_cost,
                    stop_loss=stop_loss,
                    entry_time=datetime.now(),
                    current_price=avg_cost,
                    highest_price=avg_cost,
                    trailing_percent=settings.default_stop_loss
                )
                
                position_manager.positions[symbol] = new_position
                synced.append(symbol)
                add_log(f"🔄 Synced: {symbol} x {shares} @ ${avg_cost:.2f}", "info")
                logger.info(f"Synced {symbol} - Total: {len(position_manager.positions)}")
        
        return {
            "success": True, 
            "synced": synced, 
            "count": len(synced),
            "total_positions": len(position_manager.positions)
        }
    except Exception as e:
        logger.error(f"Sync error: {e}", exc_info=True)
        return {"success": False, "error": str(e)}

# ==================================================
# Market Status
# ==================================================

@app.get("/api/market-status")
async def get_market_status():
    from app.core.ib_connector import ib_connector
    
    ny_now = datetime.now(NY_TZ)
    
    is_market = ib_connector.is_market_hours()
    is_extended = ib_connector.is_extended_hours()
    
    if is_market:
        status = "🟢 Market Open"
        order_type = "MARKET"
    elif is_extended:
        status = "🟡 Extended Hours"
        order_type = "LIMIT"
    else:
        status = "🔴 Market Closed"
        order_type = "N/A"
    
    return {
        "status": status,
        "is_market_hours": is_market,
        "is_extended_hours": is_extended,
        "order_type": order_type,
        "ny_time": ny_now.strftime("%H:%M:%S"),
        "ny_date": ny_now.strftime("%Y-%m-%d"),
        "day_of_week": ny_now.strftime("%A"),
        "trading_mode": settings.trading_hours_mode
    }


# ==================================================
# Telegram
# ==================================================

@app.post("/test/telegram")
async def test_telegram():
    from app.core.telegram import telegram_notifier
    success = await telegram_notifier.send_message("🤖 בדיקת חיבור - הבוט עובד!")
    if success:
        add_log("📱 Telegram test sent", "info")
    return {"success": success}


# ==================================================
# Activity Logs
# ==================================================

@app.get("/api/logs")
async def get_logs():
    return {"logs": activity_logs[-50:]}


# ==================================================
# Watchlist
# ==================================================

@app.get("/api/watchlist")
async def get_watchlist():
    from app.trading.scanner import stock_scanner
    return {"watchlist": stock_scanner.get_watchlist()}


@app.post("/api/watchlist/add")
async def add_to_watchlist(symbol: str):
    from app.trading.scanner import stock_scanner
    stock_scanner.add_to_watchlist(symbol.upper(), source="manual")
    add_log(f"➕ Added {symbol.upper()} to watchlist", "info")
    return {"success": True, "symbol": symbol.upper()}


@app.delete("/api/watchlist/{symbol}")
async def remove_from_watchlist(symbol: str):
    from app.trading.scanner import stock_scanner
    stock_scanner.remove_from_watchlist(symbol.upper())
    add_log(f"➖ Removed {symbol.upper()} from watchlist", "info")
    return {"success": True}


# ==================================================
# Scanner
# ==================================================

@app.get("/api/scanner/status")
async def scanner_status():
    from app.trading.scanner import stock_scanner
    return stock_scanner.get_status()


# ==================================================
# Bot Control
# ==================================================

@app.post("/api/bot/start")
async def start_bot():
    from app.trading.trading_engine import trading_engine
    import asyncio
    
    if trading_engine.running:
        return {"success": False, "message": "Bot is already running"}
    
    asyncio.create_task(trading_engine.start())
    add_log("▶️ Bot started", "success")
    return {"success": True}


@app.post("/api/bot/stop")
async def stop_bot():
    from app.trading.trading_engine import trading_engine
    
    if not trading_engine.running:
        return {"success": False, "message": "Bot is not running"}
    
    await trading_engine.stop()
    add_log("⏹️ Bot stopped", "warning")
    return {"success": True}


@app.get("/api/bot/status")
async def get_bot_status():
    from app.trading.trading_engine import trading_engine
    from app.trading.position_manager import position_manager
    
    status = trading_engine.get_status()
    status["daily_pnl"] = position_manager.get_daily_pnl()
    return status


# ==================================================
# Manual Trading
# ==================================================

@app.post("/api/trade/buy")
async def manual_buy(
    symbol: str, 
    shares: int, 
    limit_price: float = None,
    stop_type: str = "trailing",  # "fixed" or "trailing"
    stop_percent: float = None
):
    """
    קנייה ידנית של מניה.
    stop_type: "fixed" = סטופ קבוע, "trailing" = סטופ נגרר
    """
    from app.core.ib_connector import ib_connector
    from app.trading.position_manager import position_manager
    from app.core.telegram import telegram_notifier
    
    if not ib_connector.is_connected():
        return {"success": False, "error": "Not connected to IB"}
    
    symbol = symbol.upper()
    
    if position_manager.get_position(symbol):
        return {"success": False, "error": f"Already have position in {symbol}"}
    
    if len(position_manager.positions) >= settings.max_positions:
        return {"success": False, "error": f"Max positions ({settings.max_positions}) reached"}
    
    try:
        result = await ib_connector.buy_stock(symbol, shares, limit_price)
        
        if "error" in result:
            return {"success": False, "error": result["error"]}
        
        entry_price = limit_price
        if not entry_price:
            entry_price = await ib_connector.get_stock_price(symbol)
        
        if not entry_price:
            return {"success": False, "error": "Could not get entry price"}
        
        # קביעת סטופ
        stop_pct = stop_percent or settings.default_stop_loss
        stop_loss = round(entry_price * (1 - stop_pct / 100), 2)
        
        # פתיחת פוזיציה
        position = position_manager.open_position(
            symbol=symbol,
            shares=shares,
            entry_price=entry_price,
            stop_loss=stop_loss,
            order_id=result.get('order_id')
        )
        
        if position:
            # שמירת סוג הסטופ
            position.stop_type = stop_type
            position.stop_percent = stop_pct
            
            await telegram_notifier.send_message(
                f"🟢 MANUAL BUY: {symbol}\n"
                f"📊 Shares: {shares}\n"
                f"💰 Price: ${entry_price:.2f}\n"
                f"🛑 Stop ({stop_type}): ${stop_loss:.2f} ({stop_pct}%)\n"
                f"📦 Total: ${shares * entry_price:.2f}"
            )
            
            add_log(f"🟢 BUY: {symbol} x {shares} @ ${entry_price:.2f}", "success")
        
        return {
            "success": True,
            "symbol": symbol,
            "shares": shares,
            "entry_price": entry_price,
            "stop_loss": stop_loss,
            "stop_type": stop_type,
            "order": result
        }
        
    except Exception as e:
        logger.error(f"Manual buy error: {e}")
        return {"success": False, "error": str(e)}


@app.post("/api/trade/sell")
async def manual_sell(symbol: str, shares: int = None, limit_price: float = None):
    """מכירה ידנית של מניה."""
    from app.core.ib_connector import ib_connector
    from app.trading.position_manager import position_manager, CloseReason
    from app.core.telegram import telegram_notifier
    
    if not ib_connector.is_connected():
        return {"success": False, "error": "Not connected to IB"}
    
    symbol = symbol.upper()
    
    position = position_manager.get_position(symbol)
    if not position:
        return {"success": False, "error": f"No position in {symbol}"}
    
    if shares is None:
        shares = position.shares
    
    try:
        result = await ib_connector.sell_stock(symbol, shares, limit_price)
        
        if "error" in result:
            return {"success": False, "error": result["error"]}
        
        exit_price = limit_price
        if not exit_price:
            exit_price = await ib_connector.get_stock_price(symbol)
        
        if not exit_price:
            exit_price = position.current_price
        
        pnl = (exit_price - position.entry_price) * shares
        pnl_percent = ((exit_price / position.entry_price) - 1) * 100
        
        closed = position_manager.close_position(symbol, exit_price, CloseReason.MANUAL)
        
        emoji = "🟢" if pnl >= 0 else "🔴"
        await telegram_notifier.send_message(
            f"📤 MANUAL SELL: {symbol}\n"
            f"📊 Shares: {shares}\n"
            f"💰 Exit: ${exit_price:.2f}\n"
            f"{emoji} P&L: ${pnl:.2f} ({pnl_percent:+.2f}%)"
        )
        
        add_log(f"📤 SELL: {symbol} @ ${exit_price:.2f} | P&L: ${pnl:.2f}", "success" if pnl >= 0 else "warning")
        
        return {
            "success": True,
            "symbol": symbol,
            "shares": shares,
            "exit_price": exit_price,
            "pnl": pnl,
            "pnl_percent": pnl_percent,
            "order": result
        }
        
    except Exception as e:
        logger.error(f"Manual sell error: {e}")
        return {"success": False, "error": str(e)}


@app.post("/api/trade/close-all")
async def close_all_positions():
    """סוגר את כל הפוזיציות."""
    from app.trading.position_manager import position_manager
    from app.core.telegram import telegram_notifier
    
    positions_list = list(position_manager.positions.keys())
    
    if not positions_list:
        return {"success": False, "error": "No open positions"}
    
    results = []
    total_pnl = 0
    
    for symbol in positions_list:
        try:
            result = await manual_sell(symbol)
            results.append(result)
            if result.get("success"):
                total_pnl += result.get("pnl", 0)
        except Exception as e:
            results.append({"symbol": symbol, "error": str(e)})
    
    await telegram_notifier.send_message(f"📦 CLOSED ALL POSITIONS\nTotal P&L: ${total_pnl:.2f}")
    add_log(f"📦 Closed all positions | P&L: ${total_pnl:.2f}", "info")
    
    return {
        "success": True,
        "closed": len(results),
        "total_pnl": total_pnl,
        "results": results
    }


@app.put("/api/trade/update-stop/{symbol}")
async def update_stop_loss(symbol: str, new_stop: float, stop_type: str = None):
    """מעדכן את ה-Stop Loss של פוזיציה."""
    from app.trading.position_manager import position_manager
    
    symbol = symbol.upper()
    position = position_manager.get_position(symbol)
    
    if not position:
        return {"success": False, "error": f"No position in {symbol}"}
    
    old_stop = position.stop_loss
    position.stop_loss = new_stop
    
    if stop_type:
        position.stop_type = stop_type
    
    add_log(f"🛑 Stop updated: {symbol} ${old_stop:.2f} → ${new_stop:.2f}", "info")
    
    return {
        "success": True,
        "symbol": symbol,
        "old_stop": old_stop,
        "new_stop": new_stop
    }

@app.get("/api/trade/positions")
async def get_positions():
    """מחזיר את כל הפוזיציות הפתוחות."""
    from app.trading.position_manager import position_manager
    
    positions = position_manager.get_all_positions()
    return {"positions": positions}
    
    # יוצרים עותק של הרשימה כדי למנוע שגיאה
    positions_copy = dict(position_manager.positions)
    
    for symbol, pos in positions_copy.items():
        current_price = pos.current_price
        
        # קבלת מחיר נוכחי
        if ib_connector.is_connected():
            try:
                price = await ib_connector.get_stock_price(symbol)
                if price:
                    current_price = price
                    pos.current_price = price
                    # עדכון trailing stop אם רלוונטי
                    if hasattr(pos, 'stop_type') and pos.stop_type == "trailing":
                        pos.update_trailing_stop(price)
            except Exception as e:
                logger.warning(f"Could not get price for {symbol}: {e}")
        
        positions.append({
            "symbol": pos.symbol,
            "shares": pos.shares,
            "entry_price": pos.entry_price,
            "current_price": current_price,
            "highest_price": pos.highest_price,
            "stop_loss": pos.stop_loss,
            "stop_type": getattr(pos, 'stop_type', 'trailing'),
            "stop_percent": getattr(pos, 'stop_percent', settings.default_stop_loss),
            "pnl": pos.pnl,
            "pnl_percent": pos.pnl_percent,
            "entry_time": pos.entry_time.isoformat()
        })
    
    return {"positions": positions}

# ==================================================
# Trade History
# ==================================================

@app.get("/api/trades/history")
async def get_trades_history():
    """מחזיר היסטוריית עסקאות."""
    from app.trading.position_manager import position_manager
    
    closed_trades = []
    
    for closed in position_manager.closed_positions:
        closed_trades.append({
            "symbol": closed.symbol,
            "shares": closed.shares,
            "entry_price": closed.entry_price,
            "exit_price": closed.exit_price,
            "entry_time": closed.entry_time.isoformat(),
            "exit_time": closed.exit_time.isoformat(),
            "pnl": closed.pnl,
            "pnl_percent": closed.pnl_percent,
            "reason": closed.reason.value if closed.reason else "unknown",
            "highest_price": closed.highest_price
        })
    
    today = datetime.now().date()
    today_closed = [t for t in closed_trades if t["exit_time"].startswith(str(today))]
    today_pnl = sum(t["pnl"] for t in today_closed)
    
    return {
        "closed_trades": closed_trades,
        "today_trades": len(today_closed),
        "today_pnl": today_pnl
    }


# ==================================================
# Chart Data
# ==================================================

@app.get("/api/chart/{symbol}")
async def get_chart_data(symbol: str, bars: int = 100):
    from app.core.ib_connector import ib_connector
    from app.trading.indicators import calculate_all_indicators
    from app.trading.position_manager import position_manager
    import pandas as pd
    
    if not ib_connector.is_connected():
        return {"error": "Not connected to IB"}
    
    try:
        historical = await ib_connector.get_historical_bars(symbol.upper(), '2 D', '1 min')
        
        if not historical:
            return {"error": "No data available", "symbol": symbol}
        
        df = pd.DataFrame(historical)
        df.columns = ['date', 'open', 'high', 'low', 'close', 'volume']
        df = calculate_all_indicators(df)
        df = df.tail(bars)
        
        position = position_manager.get_position(symbol.upper())
        position_data = None
        if position:
            position_data = {
                "entry_price": position.entry_price,
                "stop_loss": position.stop_loss,
                "highest_price": position.highest_price,
                "current_price": position.current_price
            }
        
        return {
            "symbol": symbol.upper(),
            "candles": [
                {
                    "time": row['date'],
                    "open": round(row['open'], 4),
                    "high": round(row['high'], 4),
                    "low": round(row['low'], 4),
                    "close": round(row['close'], 4),
                    "volume": int(row['volume'])
                }
                for _, row in df.iterrows()
            ],
            "position": position_data,
            "last_price": round(df['close'].iloc[-1], 4),
            "last_update": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting chart data for {symbol}: {e}")
        return {"error": str(e), "symbol": symbol}


# ==================================================
# Settings
# ==================================================

@app.get("/settings")
async def get_settings():
    return {
        "max_positions": settings.max_positions,
        "position_size": settings.position_size,
        "stop_loss": settings.default_stop_loss,
        "take_profit": settings.default_take_profit,
        "daily_loss_limit": settings.daily_loss_limit,
        "min_price": settings.min_price,
        "max_price": settings.max_price,
        "min_volume": settings.min_volume,
        "trading_hours_mode": settings.trading_hours_mode
    }