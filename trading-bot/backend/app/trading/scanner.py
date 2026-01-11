"""
Stock Scanner
=============
סריקת מניות ומעקב.
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Set
from datetime import datetime

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class WatchlistItem:
    """פריט ברשימת מעקב."""
    symbol: str
    added_at: datetime
    source: str = "manual"
    last_price: float = 0.0
    last_volume: int = 0
    last_update: Optional[datetime] = None


class StockScanner:
    """סורק מניות."""
    
    def __init__(self):
        self.watchlist: Dict[str, WatchlistItem] = {}
        self.traded_today: Set[str] = set()
        self.last_scan: Optional[datetime] = None
        
        self.min_price = settings.min_price
        self.max_price = settings.max_price
        self.min_volume = settings.min_daily_volume
        
        logger.info(f"Scanner initialized | Price: ${self.min_price}-${self.max_price} | Min Volume: {self.min_volume:,}")
    
    def add_to_watchlist(self, symbol: str, source: str = "manual") -> bool:
        """מוסיף מניה לרשימת המעקב."""
        if symbol in self.watchlist:
            return False
        
        self.watchlist[symbol] = WatchlistItem(
            symbol=symbol,
            added_at=datetime.now(),
            source=source
        )
        
        logger.info(f"➕ Added {symbol} to watchlist (source: {source})")
        return True
    
    def remove_from_watchlist(self, symbol: str) -> bool:
        """מסיר מניה מרשימת המעקב."""
        if symbol not in self.watchlist:
            return False
        
        del self.watchlist[symbol]
        logger.info(f"➖ Removed {symbol} from watchlist")
        return True
    
    def update_stock_data(self, symbol: str, price: float, volume: int):
        """מעדכן נתוני מניה."""
        if symbol in self.watchlist:
            item = self.watchlist[symbol]
            item.last_price = price
            item.last_volume = volume
            item.last_update = datetime.now()
    
    def get_watchlist(self) -> List[dict]:
        """מחזיר את רשימת המעקב."""
        return [
            {
                "symbol": item.symbol,
                "source": item.source,
                "last_price": item.last_price,
                "last_volume": item.last_volume,
                "added_at": item.added_at.isoformat()
            }
            for item in self.watchlist.values()
        ]
    
    def get_watchlist_symbols(self) -> List[str]:
        """מחזיר רשימת סימולים."""
        return list(self.watchlist.keys())
    
    def mark_as_traded(self, symbol: str):
        """מסמן מניה כנסחרת היום."""
        self.traded_today.add(symbol)
        logger.info(f"📌 Marked {symbol} as traded today")
    
    def is_traded_today(self, symbol: str) -> bool:
        """בודק אם סחרנו במניה היום."""
        return symbol in self.traded_today
    
    def reset_daily(self):
        """איפוס יומי."""
        self.traded_today.clear()
        self.watchlist.clear()
        logger.info("🔄 Daily reset completed")
    
    def get_status(self) -> dict:
        """מחזיר סטטוס הסקרינר."""
        return {
            "watchlist_count": len(self.watchlist),
            "traded_today_count": len(self.traded_today),
            "last_scan": self.last_scan.isoformat() if self.last_scan else None,
            "settings": {
                "min_price": self.min_price,
                "max_price": self.max_price,
                "min_volume": self.min_volume
            }
        }


# Instance גלובלי
stock_scanner = StockScanner()