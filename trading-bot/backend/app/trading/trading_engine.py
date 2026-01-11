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
import pytz

from app.config import settings
from app.core.ib_connector import ib_connector
from app.core.telegram import telegram_notifier
from app.trading.indicators import calculate_all_indicators
from app.trading.signals import signal_generator, EntrySignal
from app.trading.position_manager import position_manager, CloseReason
from app.trading.scanner import stock_scanner

logger = logging.getLogger(__name__)

NY_TZ = pytz.timezone('America/New_York')


class TradingEngine:
    """מנוע המסחר הראשי."""
    
    def __init__(self):
        self.running = False
        self.scan_interval = settings.scan_interval_seconds
        self.position_size = settings.position_size
        self.max_positions = settings.max_positions
        self.cycle_count = 0
        
        logger.info("TradingEngine initialized")
    
    async def start(self):
        """מתחיל את הבוט."""
        if self.running:
            logger.warning("Engine already running")
            return
        
        self.running = True
        logger.info("=" * 50)
        logger.info("🚀 TRADING ENGINE STARTED")
        logger.info("=" * 50)
        
        await telegram_notifier.notify_bot_started()
        
        while self.running:
            try:
                self.cycle_count += 1
                await self._run_cycle()
            except Exception as e:
                logger.error(f"❌ Error in cycle #{self.cycle_count}: {e}")
                await telegram_notifier.notify_error(f"שגיאה בלולאה: {e}")
            
            await asyncio.sleep(self.scan_interval)
    
    async def stop(self):
        """עוצר את הבוט."""
        self.running = False
        logger.info("=" * 50)
        logger.info("🛑 TRADING ENGINE STOPPED")
        logger.info("=" * 50)
        
        stats = position_manager.get_daily_stats()
        await telegram_notifier.notify_daily_summary(
            total_trades=stats['total_trades'],
            winning_trades=stats['winning_trades'],
            total_pnl=stats['total_pnl']
        )
        
        await telegram_notifier.notify_bot_stopped()
    
    async def _run_cycle(self):
        """מריץ סבב אחד של הבוט."""
        ny_time = datetime.now(NY_TZ).strftime('%H:%M:%S')
        
        # בדיקת חיבור
        if not ib_connector.is_connected():
            logger.warning("⚠️  Not connected to IB, reconnecting...")
            connected = await ib_connector.connect()
            if not connected:
                logger.error("❌ Failed to connect to IB")
                return
        
        # כותרת סבב
        open_pos = len(position_manager.get_symbols())
        daily_pnl = position_manager.get_daily_pnl()
        pnl_emoji = "🟢" if daily_pnl >= 0 else "🔴"
        
        logger.info(f"━━━ Cycle #{self.cycle_count} | NY: {ny_time} | Positions: {open_pos}/{self.max_positions} | {pnl_emoji} P&L: ${daily_pnl:.2f} ━━━")
        
        # שלב 1: עדכון פוזיציות
        await self._update_positions()
        
        # שלב 2: סריקה להזדמנויות
        if position_manager.can_open_position:
            await self._scan_for_entries()
        else:
            if position_manager.is_near_market_close():
                logger.info("⏰ Market closing soon - not scanning for new entries")
            else:
                logger.info(f"📊 Max positions ({self.max_positions}) reached - not scanning")
    
    async def _update_positions(self):
        """מעדכן מחירים ובודק Trailing Stop ו-EOD."""
        symbols = position_manager.get_symbols()
        
        if not symbols:
            return
        
        logger.info(f"📍 Updating {len(symbols)} positions...")
        
        for symbol in symbols:
            try:
                price = await ib_connector.get_stock_price(symbol)
                if not price:
                    logger.warning(f"   ⚠️  {symbol}: Could not get price")
                    continue
                
                position = position_manager.get_position(symbol)
                if position:
                    pnl = (price - position.entry_price) * position.shares
                    pnl_pct = ((price - position.entry_price) / position.entry_price) * 100
                    pnl_emoji = "🟢" if pnl >= 0 else "🔴"
                    
                    logger.info(f"   {symbol}: ${price:.2f} | Stop: ${position.stop_loss:.2f} | High: ${position.highest_price:.2f} | {pnl_emoji} {pnl_pct:+.1f}%")
                
                action = position_manager.update_price(symbol, price)
                
                if action:
                    logger.info(f"   🔔 {symbol}: {action} triggered!")
                    await self._close_position(symbol, price, action)
                    
            except Exception as e:
                logger.error(f"   ❌ {symbol}: Error - {e}")
    
    async def _close_position(self, symbol: str, price: float, reason: str):
        """סוגר פוזיציה."""
        position = position_manager.get_position(symbol)
        if not position:
            return
        
        logger.info(f"📤 Closing {symbol} @ ${price:.2f} | Reason: {reason}")
        
        try:
            result = await ib_connector.sell_stock(symbol, position.shares)
            
            if "error" not in result:
                if "TRAILING" in reason:
                    close_reason = CloseReason.TRAILING_STOP
                elif "END_OF_DAY" in reason:
                    close_reason = CloseReason.END_OF_DAY
                else:
                    close_reason = CloseReason.MANUAL
                
                closed = position_manager.close_position(symbol, price, close_reason)
                
                if closed:
                    pnl_emoji = "🟢" if closed.pnl >= 0 else "🔴"
                    logger.info(f"   ✅ {symbol} CLOSED | {pnl_emoji} P&L: ${closed.pnl:.2f} ({closed.pnl_percent:+.1f}%)")
                    
                    await telegram_notifier.notify_position_closed(
                        symbol=symbol,
                        entry_price=closed.entry_price,
                        exit_price=price,
                        pnl=closed.pnl,
                        reason=close_reason.value
                    )
            else:
                logger.error(f"   ❌ Failed to sell {symbol}: {result}")
                
        except Exception as e:
            logger.error(f"   ❌ Error closing {symbol}: {e}")
    
    async def _scan_for_entries(self):
        """סורק מניות ומחפש איתותי כניסה."""
        logger.info("🔍 Scanning market for opportunities...")
        
        top_gainers = await ib_connector.scan_top_gainers(
            min_price=settings.min_price,
            max_price=settings.max_price
        )
        
        symbols_to_check = list(set(top_gainers))
        
        watchlist = stock_scanner.get_watchlist_symbols()
        symbols_to_check.extend(watchlist)
        symbols_to_check = list(set(symbols_to_check))
        
        logger.info(f"   📋 Found {len(top_gainers)} gainers, {len(symbols_to_check)} total to check")
        
        signals_found = 0
        
        for symbol in symbols_to_check:
            if stock_scanner.is_traded_today(symbol):
                continue
            
            if symbol in position_manager.get_symbols():
                continue
            
            if not position_manager.can_open_position:
                logger.info("   ⚠️  Max positions reached, stopping scan")
                break
            
            try:
                bars = await ib_connector.get_historical_bars(symbol, '2 D', '1 min')
                
                if not bars or len(bars) < 50:
                    continue
                
                df = pd.DataFrame(bars)
                df.columns = ['date', 'open', 'high', 'low', 'close', 'volume']
                
                df = calculate_all_indicators(df)
                
                current_price = df['close'].iloc[-1]
                current_volume = df['volume'].iloc[-1]
                stock_scanner.add_to_watchlist(symbol, source="scanner")
                stock_scanner.update_stock_data(symbol, current_price, int(current_volume))
                
                signal = signal_generator.check_entry_signal(
                    df, 
                    symbol,
                    current_positions=position_manager.get_symbols()
                )
                
                if signal:
                    signals_found += 1
                    logger.info(f"   🎯 SIGNAL: {symbol} | Score: {signal.score} | Price: ${signal.entry_price:.2f}")
                    await self._execute_entry(signal)
                    
            except Exception as e:
                logger.error(f"   ❌ Error scanning {symbol}: {e}")
            
            await asyncio.sleep(1)
        
        logger.info(f"   ✅ Scan complete: {signals_found} signals found")
    
    async def _execute_entry(self, signal: EntrySignal):
        """מבצע כניסה לעסקה."""
        symbol = signal.symbol
        
        shares = int(self.position_size / signal.entry_price)
        if shares < 1:
            logger.warning(f"   ⚠️  {symbol}: Position size too small")
            return
        
        logger.info(f"📥 Entering {symbol}: {shares} shares @ ${signal.entry_price:.2f}")
        
        try:
            await telegram_notifier.notify_entry_signal(
                symbol=symbol,
                price=signal.entry_price,
                stop_loss=signal.stop_loss,
                take_profit=signal.entry_price * 1.2,  # לא בשימוש אבל נדרש
                score=signal.score
            )
            
            result = await ib_connector.buy_stock(symbol, shares)
            
            if "error" not in result:
                position = position_manager.open_position(
                    symbol=symbol,
                    shares=shares,
                    entry_price=signal.entry_price,
                    stop_loss=signal.stop_loss,
                    order_id=result.get('order_id')
                )
                
                if position:
                    stock_scanner.mark_as_traded(symbol)
                    
                    logger.info(f"   ✅ {symbol} OPENED | {shares} shares @ ${signal.entry_price:.2f} | Stop: ${position.stop_loss:.2f}")
                    
                    await telegram_notifier.notify_position_opened(
                        symbol=symbol,
                        shares=shares,
                        price=signal.entry_price,
                        stop_loss=position.stop_loss,
                        take_profit=0
                    )
            else:
                logger.error(f"   ❌ Failed to buy {symbol}: {result}")
                await telegram_notifier.notify_error(f"נכשל בקניית {symbol}: {result.get('error')}")
                
        except Exception as e:
            logger.error(f"   ❌ Error executing entry for {symbol}: {e}")
            await telegram_notifier.notify_error(f"שגיאה בכניסה ל-{symbol}: {e}")
    
    def get_status(self) -> dict:
        """מחזיר סטטוס הבוט."""
        return {
            "running": self.running,
            "connected": ib_connector.is_connected(),
            "cycle_count": self.cycle_count,
            "positions": position_manager.get_all_positions(),
            "stats": position_manager.get_daily_stats(),
            "watchlist_count": len(stock_scanner.get_watchlist()),
            "scan_interval": self.scan_interval,
            "max_positions": self.max_positions,
            "ny_time": datetime.now(NY_TZ).strftime('%H:%M:%S')
        }


# Instance גלובלי
trading_engine = TradingEngine()