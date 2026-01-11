"""
Position Manager
================
ניהול פוזיציות פתוחות עם Trailing Stop Loss.
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime, time
from enum import Enum
import pytz

from app.config import settings

logger = logging.getLogger(__name__)

# אזור זמן של ניו יורק
NY_TZ = pytz.timezone('America/New_York')


class CloseReason(Enum):
    """סיבות לסגירת פוזיציה."""
    TRAILING_STOP = "Trailing Stop"
    END_OF_DAY = "End of Day"
    MANUAL = "Manual"
    DAILY_LOSS_LIMIT = "Daily Loss Limit"


@dataclass
class Position:
    """מייצג פוזיציה פתוחה עם Trailing Stop."""
    symbol: str
    shares: int
    entry_price: float
    stop_loss: float
    entry_time: datetime
    order_id: Optional[int] = None
    current_price: float = 0.0
    highest_price: float = 0.0  # המחיר הגבוה ביותר מאז הכניסה
    trailing_percent: float = 5.0  # אחוז הסטופ הנגרר
    
    def __post_init__(self):
        """אתחול לאחר יצירה."""
        if self.highest_price == 0:
            self.highest_price = self.entry_price
        if self.current_price == 0:
            self.current_price = self.entry_price
    
    @property
    def pnl(self) -> float:
        """רווח/הפסד בדולרים."""
        return (self.current_price - self.entry_price) * self.shares
    
    @property
    def pnl_percent(self) -> float:
        """רווח/הפסד באחוזים."""
        if self.entry_price == 0:
            return 0.0
        return ((self.current_price - self.entry_price) / self.entry_price) * 100
    
    def update_trailing_stop(self, new_price: float) -> float:
        """
        מעדכן את הסטופ הנגרר.
        
        Returns:
        --------
        float
            ערך הסטופ החדש
        """
        self.current_price = new_price
        
        # אם המחיר עלה - מעדכנים את השיא והסטופ
        if new_price > self.highest_price:
            self.highest_price = new_price
            # הסטופ הנגרר = המחיר הגבוה ביותר פחות X אחוז
            self.stop_loss = self.highest_price * (1 - self.trailing_percent / 100)
            logger.debug(f"{self.symbol}: New high ${new_price:.2f}, Stop updated to ${self.stop_loss:.2f}")
        
        return self.stop_loss


@dataclass
class ClosedPosition:
    """מייצג פוזיציה שנסגרה."""
    symbol: str
    shares: int
    entry_price: float
    exit_price: float
    entry_time: datetime
    exit_time: datetime
    reason: CloseReason
    highest_price: float = 0.0
    
    @property
    def pnl(self) -> float:
        """רווח/הפסד בדולרים."""
        return (self.exit_price - self.entry_price) * self.shares
    
    @property
    def pnl_percent(self) -> float:
        """רווח/הפסד באחוזים."""
        if self.entry_price == 0:
            return 0.0
        return ((self.exit_price - self.entry_price) / self.entry_price) * 100


class PositionManager:
    """מנהל פוזיציות עם Trailing Stop Loss."""
    
    def __init__(self):
        self.positions: Dict[str, Position] = {}
        self.closed_positions: List[ClosedPosition] = []
        self.max_positions = settings.max_positions
        self.daily_loss_limit = settings.daily_loss_limit
        self.trailing_stop_percent = settings.default_stop_loss  # אחוז הסטופ הנגרר
        
        # שעת סגירה - שעה לפני סוף המסחר (15:00 NY = 3:00 PM)
        self.close_positions_time = time(15, 0)  # 3:45 PM NY (שעה לפני 4:00 PM)
        
        logger.info(f"PositionManager initialized | Max: {self.max_positions} | Trailing Stop: {self.trailing_stop_percent}%")
    
    @property
    def can_open_position(self) -> bool:
        """בודק אם אפשר לפתוח פוזיציה חדשה."""
        if len(self.positions) >= self.max_positions:
            return False
        
        daily_pnl = self.get_daily_pnl()
        if daily_pnl <= -self.daily_loss_limit:
            logger.warning(f"Daily loss limit reached: ${daily_pnl:.2f}")
            return False
        
        # לא פותחים פוזיציות חדשות אחרי 15:00 NY
        if self.is_near_market_close():
            logger.info("Market closing soon, not opening new positions")
            return False
        
        return True
    
    def is_near_market_close(self) -> bool:
        """בודק אם קרובים לסוף המסחר."""
        ny_now = datetime.now(NY_TZ).time()
        return ny_now >= self.close_positions_time
    
    def should_close_for_eod(self) -> bool:
        """בודק אם צריך לסגור פוזיציות לקראת סוף היום."""
        ny_now = datetime.now(NY_TZ).time()
        return ny_now >= self.close_positions_time
    
    def open_position(
        self,
        symbol: str,
        shares: int,
        entry_price: float,
        stop_loss: float = None,
        take_profit: float = None,  # לא בשימוש יותר
        order_id: Optional[int] = None
    ) -> Optional[Position]:
        """פותח פוזיציה חדשה עם Trailing Stop."""
        if symbol in self.positions:
            logger.warning(f"Position already exists for {symbol}")
            return None
        
        if not self.can_open_position:
            logger.warning("Cannot open new position")
            return None
        
        # סטופ התחלתי - X% מתחת למחיר הכניסה
        initial_stop = entry_price * (1 - self.trailing_stop_percent / 100)
        
        position = Position(
            symbol=symbol,
            shares=shares,
            entry_price=entry_price,
            stop_loss=initial_stop,
            entry_time=datetime.now(),
            order_id=order_id,
            current_price=entry_price,
            highest_price=entry_price,
            trailing_percent=self.trailing_stop_percent
        )
        
        self.positions[symbol] = position
        logger.info(f"📈 Position opened: {symbol} x {shares} @ ${entry_price:.2f} | Trailing Stop: ${initial_stop:.2f}")
        
        return position
    
    def close_position(
        self,
        symbol: str,
        exit_price: float,
        reason: CloseReason
    ) -> Optional[ClosedPosition]:
        """סוגר פוזיציה."""
        if symbol not in self.positions:
            logger.warning(f"No position found for {symbol}")
            return None
        
        position = self.positions[symbol]
        
        closed = ClosedPosition(
            symbol=symbol,
            shares=position.shares,
            entry_price=position.entry_price,
            exit_price=exit_price,
            entry_time=position.entry_time,
            exit_time=datetime.now(),
            reason=reason,
            highest_price=position.highest_price
        )
        
        self.closed_positions.append(closed)
        del self.positions[symbol]
        
        logger.info(f"📉 Position closed: {symbol} | P&L: ${closed.pnl:.2f} ({closed.pnl_percent:.1f}%) | High: ${closed.highest_price:.2f} | Reason: {reason.value}")
        
        return closed
    
    def update_price(self, symbol: str, current_price: float) -> Optional[str]:
        """
        מעדכן מחיר נוכחי ובודק Trailing Stop ו-EOD.
        
        Returns:
        --------
        Optional[str]
            פעולה לביצוע ("TRAILING_STOP", "END_OF_DAY") או None
        """
        if symbol not in self.positions:
            return None
        
        position = self.positions[symbol]
        
        # עדכון הסטופ הנגרר
        new_stop = position.update_trailing_stop(current_price)
        
        # בדיקת סוף יום
        if self.should_close_for_eod():
            logger.info(f"⏰ End of day - closing {symbol} @ ${current_price:.2f}")
            return "END_OF_DAY"
        
        # בדיקת Trailing Stop
        if current_price <= position.stop_loss:
            logger.warning(f"🛑 Trailing Stop triggered for {symbol} @ ${current_price:.2f} (Stop: ${position.stop_loss:.2f})")
            return "TRAILING_STOP"
        
        return None
    
    def get_position(self, symbol: str) -> Optional[Position]:
        """מחזיר פוזיציה לפי סימול."""
        return self.positions.get(symbol)
    
    def get_symbols(self) -> List[str]:
        """מחזיר רשימת סימולים עם פוזיציות פתוחות."""
        return list(self.positions.keys())
    
    def get_all_positions(self) -> List[dict]:
        """מחזיר את כל הפוזיציות הפתוחות."""
        return [
            {
                "symbol": p.symbol,
                "shares": p.shares,
                "entry_price": p.entry_price,
                "current_price": p.current_price,
                "highest_price": p.highest_price,
                "stop_loss": p.stop_loss,
                "trailing_percent": p.trailing_percent,
                "pnl": p.pnl,
                "pnl_percent": p.pnl_percent,
                "entry_time": p.entry_time.isoformat()
            }
            for p in self.positions.values()
        ]
    
    def get_daily_pnl(self) -> float:
        """מחזיר רווח/הפסד יומי."""
        today = datetime.now().date()
        
        daily_pnl = 0.0
        for closed in self.closed_positions:
            if closed.exit_time.date() == today:
                daily_pnl += closed.pnl
        
        # מוסיף P&L לא ממומש
        for position in self.positions.values():
            daily_pnl += position.pnl
        
        return daily_pnl
    
    def get_daily_stats(self) -> dict:
        """מחזיר סטטיסטיקות יומיות."""
        today = datetime.now().date()
        
        today_closed = [c for c in self.closed_positions if c.exit_time.date() == today]
        
        total_trades = len(today_closed)
        winning_trades = len([c for c in today_closed if c.pnl > 0])
        total_pnl = sum(c.pnl for c in today_closed)
        
        return {
            "total_trades": total_trades,
            "winning_trades": winning_trades,
            "losing_trades": total_trades - winning_trades,
            "win_rate": (winning_trades / total_trades * 100) if total_trades > 0 else 0,
            "total_pnl": total_pnl,
            "open_positions": len(self.positions),
            "max_positions": self.max_positions
        }


# Instance גלובלי
position_manager = PositionManager()