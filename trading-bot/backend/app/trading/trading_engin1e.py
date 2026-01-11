"""
Trading Engine
==============
המוח של הבוט - מחבר את כל החלקים ומפעיל את הלוגיקה.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional
import pandas as pd

from app.config import settings
from app.core.ib_connector import ib_connector
from app.core.telegram import telegram_notifier
from app.trading.indicators import calculate_all_indicators
from app.trading.signals import signal_generator, EntrySignal
from app.trading.position_manager import position_manager, CloseReason
from app.trading.scanner import stock_scanner

logger = logging.getLogger(__name__)


class TradingEngine:
    """
    מנוע המסחר הראשי.
    
    שימוש:
    ------
    engine = TradingEngine()
    await engine.start()
    """
    
    def __init__(self):
        self.running = False
        self.scan_interval = settings.scan_interval_seconds
        self.position_size = settings.position_size
        self.max_positions = settings.max_positions
        
        logger.info("TradingEngine initialized")
    
    async def start(self):
        """מתחיל את הבוט."""
        if self.running:
            logger.warning("Engine already running")
            return
        
        self.running = True
        logger.info("🚀 Trading Engine started!")
        
        # שולח התראה לטלגרם
        await telegram_notifier.notify_bot_started()
        
        # לולאה ראשית
        while self.running:
            try:
                await self._run_cycle()
            except Exception as e:
                logger.error(f"Error in trading cycle: {e}")
                await telegram_notifier.notify_error(f"שגיאה בלולאה: {e}")
            
            # ממתין לסריקה הבאה
            await asyncio.sleep(self.scan_interval)
    
    async def stop(self):
        """עוצר את הבוט."""
        self.running = False
        logger.info("🛑 Trading Engine stopped")
        
        # שולח סיכום יומי
        stats = position_manager.get_daily_stats()
        await telegram_notifier.notify_daily_summary(
            total_trades=stats['total_trades'],
            winning_trades=stats['winning_trades'],
            total_pnl=stats['total_pnl']
        )
        
        await telegram_notifier.notify_bot_stopped()
    
    async def _run_cycle(self):
        """
        מריץ סבב אחד של הבוט:
        1. בודק חיבור
        2. מעדכן פוזיציות קיימות
        3. מחפש הזדמנויות חדשות
        """
        # בדיקת חיבור
        if not ib_connector.is_connected():
            logger.warning("Not connected to IB, trying to connect...")
            connected = await ib_connector.connect()
            if not connected:
                logger.error("Failed to connect to IB")
                return
        
        # שלב 1: עדכון פוזיציות קיימות
        await self._update_positions()
        
        # שלב 2: חיפוש הזדמנויות חדשות (אם יש מקום)
        if position_manager.can_open_position:
            await self._scan_for_entries()
    
    async def _update_positions(self):
        """מעדכן מחירים ובודק Stop Loss / Take Profit."""
        for symbol in position_manager.get_symbols():
            try:
                # מקבל מחיר נוכחי
                price = await ib_connector.get_stock_price(symbol)
                if not price:
                    continue
                
                # מעדכן את הפוזיציה
                action = position_manager.update_price(symbol, price)
                
                # אם צריך לסגור
                if action:
                    await self._close_position(symbol, price, action)
                    
            except Exception as e:
                logger.error(f"Error updating position {symbol}: {e}")
    
    async def _close_position(self, symbol: str, price: float, reason: str):
        """סוגר פוזיציה."""
        position = position_manager.get_position(symbol)
        if not position:
            return
        
        try:
            # שולח פקודת מכירה
            result = await ib_connector.sell_stock(symbol, position.shares)
            
            if "error" not in result:
                # מסמן כסגור
                close_reason = CloseReason.STOP_LOSS if "STOP" in reason else CloseReason.TAKE_PROFIT
                closed = position_manager.close_position(symbol, price, close_reason)
                
                if closed:
                    # שולח התראה לטלגרם
                    await telegram_notifier.notify_position_closed(
                        symbol=symbol,
                        entry_price=closed.entry_price,
                        exit_price=price,
                        pnl=closed.pnl,
                        reason=reason
                    )
                    
                    logger.info(f"✅ Position closed: {symbol} | P&L: ${closed.pnl:.2f}")
            else:
                logger.error(f"Failed to close position {symbol}: {result}")
                
        except Exception as e:
            logger.error(f"Error closing position {symbol}: {e}")
    
    async def _scan_for_entries(self):
        """סורק מניות ומחפש איתותי כניסה."""
        watchlist = stock_scanner.get_watchlist_symbols()
        
        if not watchlist:
            logger.debug("Watchlist is empty")
            return
        
        for symbol in watchlist:
            # אם כבר סחרנו במניה היום - דילוג
            if stock_scanner.is_traded_today(symbol):
                continue
            
            # אם כבר יש פוזיציה - דילוג
            if symbol in position_manager.get_symbols():
                continue
            
            try:
                # מקבל נתונים היסטוריים
                bars = await ib_connector.get_historical_bars(symbol, '2 D', '1 min')
                
                if not bars or len(bars) < 50:
                    continue
                
                # ממיר ל-DataFrame
                df = pd.DataFrame(bars)
                df.columns = ['date', 'open', 'high', 'low', 'close', 'volume']
                
                # מחשב אינדיקטורים
                df = calculate_all_indicators(df)
                
                # בודק איתות כניסה
                signal = signal_generator.check_entry_signal(
                    df, 
                    symbol,
                    current_positions=position_manager.get_symbols()
                )
                
                if signal:
                    await self._execute_entry(signal)
                    
            except Exception as e:
                logger.error(f"Error scanning {symbol}: {e}")
    
    async def _execute_entry(self, signal: EntrySignal):
        """מבצע כניסה לעסקה."""
        symbol = signal.symbol
        
        # מחשב כמות מניות
        shares = int(self.position_size / signal.entry_price)
        if shares < 1:
            logger.warning(f"Position size too small for {symbol}")
            return
        
        try:
            # שולח התראה על איתות
            await telegram_notifier.notify_entry_signal(
                symbol=symbol,
                price=signal.entry_price,
                stop_loss=signal.stop_loss,
                take_profit=signal.take_profit,
                score=signal.score
            )
            
            # שולח פקודת קנייה
            result = await ib_connector.buy_stock(symbol, shares)
            
            if "error" not in result:
                # פותח פוזיציה במערכת
                position = position_manager.open_position(
                    symbol=symbol,
                    shares=shares,
                    entry_price=signal.entry_price,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.take_profit,
                    order_id=result.get('order_id')
                )
                
                if position:
                    # מסמן שסחרנו במניה
                    stock_scanner.mark_as_traded(symbol)
                    
                    # שולח התראה
                    await telegram_notifier.notify_position_opened(
                        symbol=symbol,
                        shares=shares,
                        price=signal.entry_price,
                        stop_loss=signal.stop_loss,
                        take_profit=signal.take_profit
                    )
                    
                    logger.info(f"✅ Position opened: {symbol} x {shares} @ ${signal.entry_price:.2f}")
            else:
                logger.error(f"Failed to buy {symbol}: {result}")
                await telegram_notifier.notify_error(f"נכשל בקניית {symbol}: {result.get('error')}")
                
        except Exception as e:
            logger.error(f"Error executing entry for {symbol}: {e}")
            await telegram_notifier.notify_error(f"שגיאה בכניסה ל-{symbol}: {e}")
    
    def get_status(self) -> dict:
        """מחזיר סטטוס הבוט."""
        return {
            "running": self.running,
            "connected": ib_connector.is_connected(),
            "positions": position_manager.get_all_positions(),
            "stats": position_manager.get_daily_stats(),
            "watchlist_count": len(stock_scanner.get_watchlist()),
            "scan_interval": self.scan_interval
        }


# ==================================================
# Instance גלובלי
# ==================================================
trading_engine = TradingEngine()