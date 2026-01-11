"""
Signal Generator
================
זיהוי איתותי כניסה לפי האסטרטגיה.

האסטרטגיה (מהתמלול של תמיר):
-----------------------------
1. מחיר מעל EMA 200 (מגמת עלייה)
2. נגיעה ברצועת Keltner העליונה
3. ווליום גבוה (מעל 80K בנר דקתי)
4. ירידה חדה ("כמו סכין") - לא דשדוש
5. נר פטיש עם פטיל ארוך
6. הפטיל נוגע ב-EMA 20 או EMA 50
7. לא נכנסנו כבר באותו EMA במהלך הזה
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import logging

from app.config import settings
from app.trading.indicators import (
    calculate_all_indicators,
    is_hammer_candle,
    is_sharp_pullback,
    get_nearest_ema
)

logger = logging.getLogger(__name__)


@dataclass
class EntrySignal:
    """
    מחלקה שמייצגת איתות כניסה.
    
    dataclass = מחלקה פשוטה לאחסון נתונים.
    Python יוצר אוטומטית __init__ ו-__repr__.
    """
    symbol: str                 # סימול המניה
    timestamp: datetime         # זמן האיתות
    entry_price: float         # מחיר כניסה מומלץ
    stop_loss: float           # מחיר Stop Loss
    take_profit: float         # מחיר Take Profit
    ema_touched: str           # איזה EMA נגע (ema_20, ema_50...)
    criteria_met: Dict[str, bool]  # אילו קריטריונים התקיימו
    score: int                 # ציון (כמה קריטריונים התקיימו)
    volume: int                # ווליום בנר
    confidence: str            # רמת ביטחון: HIGH, MEDIUM, LOW


class SignalGenerator:
    """
    מחלקה לזיהוי איתותי כניסה.
    
    שימוש:
    ------
    generator = SignalGenerator()
    signal = generator.check_entry_signal(df, "AAPL")
    if signal:
        print(f"Entry signal! Buy at {signal.entry_price}")
    """
    
    def __init__(self):
        """אתחול עם ההגדרות מ-config."""
        self.min_volume = settings.min_volume
        self.default_stop_loss_pct = settings.default_stop_loss
        self.default_take_profit_pct = settings.default_take_profit
        
        # EMAs מועדפים לכניסה (מהתמלול: "הכי אוהב את הכחול ואת התכלת")
        self.preferred_emas = ['ema_20', 'ema_50']
        self.acceptable_emas = ['ema_10']
        
        # מעקב אחרי EMAs שכבר השתמשנו בהם (לכל מניה)
        # מהתמלול: "אף פעם לא אשחק במניה באותו ממוצע נע פעמיים"
        self.used_emas: Dict[str, List[str]] = {}
        
        logger.info("SignalGenerator initialized")
    
    def reset_used_emas(self, symbol: str):
        """
        מאפס את ה-EMAs שהשתמשנו בהם למניה מסוימת.
        קורא לזה כשמתחיל מהלך חדש.
        """
        self.used_emas[symbol] = []
        logger.debug(f"Reset used EMAs for {symbol}")
    
    def check_entry_signal(
        self,
        df: pd.DataFrame,
        symbol: str,
        current_positions: List[str] = None
    ) -> Optional[EntrySignal]:
        """
        בודק אם יש איתות כניסה לפי האסטרטגיה.
        
        Parameters:
        -----------
        df : pd.DataFrame
            נתוני נרות עם אינדיקטורים מחושבים
        symbol : str
            סימול המניה
        current_positions : List[str]
            רשימת מניות עם פוזיציות פתוחות
            
        Returns:
        --------
        Optional[EntrySignal]
            איתות כניסה אם יש, None אם אין
        """
        if current_positions is None:
            current_positions = []
        
        # צריך לפחות 20 נרות לחישובים
        if len(df) < 20:
            logger.debug(f"{symbol}: Not enough data ({len(df)} candles)")
            return None
        
        # אם כבר יש פוזיציה במניה הזו - לא נכנסים שוב
        if symbol in current_positions:
            logger.debug(f"{symbol}: Already have position")
            return None
        
        # הנר האחרון (הנוכחי)
        current = df.iloc[-1]
        
        # הנר הקודם
        previous = df.iloc[-2]
        
        # --------------------------------------------------
        # בדיקת כל הקריטריונים
        # --------------------------------------------------
        criteria = {}
        
        # קריטריון 1: מחיר מעל EMA 200
        criteria['above_ema_200'] = current['close'] > current['ema_200']
        
        # קריטריון 2: נגיעה ב-Keltner העליון (בנרות האחרונים)
        recent_touched_keltner = df['touched_keltner_upper'].iloc[-5:].any()
        criteria['touched_keltner'] = recent_touched_keltner
        
        # קריטריון 3: ווליום גבוה
        criteria['high_volume'] = current['volume'] >= self.min_volume
        
        # קריטריון 4: ירידה חדה
        criteria['sharp_pullback'] = is_sharp_pullback(df, lookback=3, min_drop_percent=1.0)
        
        # קריטריון 5: נר פטיש
        criteria['hammer_candle'] = is_hammer_candle(current)
        
        # קריטריון 6: נגיעה ב-EMA מועדף
        ema_name, ema_value, distance = get_nearest_ema(current, current['low'])
        
        # בודקים אם הפטיל נגע ב-EMA (עם סטייה קטנה מותרת)
        price_range = current['high'] - current['low']
        touch_threshold = price_range * 0.3  # 30% מטווח הנר
        
        touched_preferred_ema = (
            distance <= touch_threshold and 
            ema_name in self.preferred_emas
        )
        touched_acceptable_ema = (
            distance <= touch_threshold and 
            ema_name in self.acceptable_emas
        )
        criteria['touched_ema'] = touched_preferred_ema or touched_acceptable_ema
        
        # קריטריון 7: לא השתמשנו ב-EMA הזה כבר
        used_emas_for_symbol = self.used_emas.get(symbol, [])
        criteria['ema_not_used'] = ema_name not in used_emas_for_symbol
        
        # --------------------------------------------------
        # חישוב ציון
        # --------------------------------------------------
        score = sum(criteria.values())
        total_criteria = len(criteria)
        
        # --------------------------------------------------
        # החלטה: האם נכנסים?
        # --------------------------------------------------
        
        # צריך לפחות 5 קריטריונים מתוך 7
        min_score = 5
        
        # קריטריונים חובה (חייבים להתקיים)
        must_have = [
            criteria['above_ema_200'],      # חייבים להיות במגמת עלייה
            criteria['touched_keltner'],     # חייבים שנגע ב-Keltner
            criteria['touched_ema'],         # חייבים שנגע ב-EMA
        ]
        
        if score >= min_score and all(must_have):
            # יש איתות!
            
            # מחשבים Stop Loss ו-Take Profit
            entry_price = current['close']
            stop_loss = entry_price * (1 - self.default_stop_loss_pct / 100)
            take_profit = entry_price * (1 + self.default_take_profit_pct / 100)
            
            # קובעים רמת ביטחון
            if score >= 6 and touched_preferred_ema:
                confidence = "HIGH"
            elif score >= 5:
                confidence = "MEDIUM"
            else:
                confidence = "LOW"
            
            # מסמנים שהשתמשנו ב-EMA הזה
            if symbol not in self.used_emas:
                self.used_emas[symbol] = []
            self.used_emas[symbol].append(ema_name)
            
            signal = EntrySignal(
                symbol=symbol,
                timestamp=datetime.now(),
                entry_price=entry_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                ema_touched=ema_name,
                criteria_met=criteria,
                score=score,
                volume=int(current['volume']),
                confidence=confidence
            )
            
            logger.info(f"🎯 Entry signal for {symbol}: score={score}/{total_criteria}, confidence={confidence}")
            
            return signal
        
        # אין איתות
        logger.debug(f"{symbol}: No signal (score={score}/{total_criteria}, criteria={criteria})")
        return None
    
    def analyze_stock(self, df: pd.DataFrame, symbol: str) -> Dict:
        """
        מנתח מניה ומחזיר את כל המידע (גם אם אין איתות).
        שימושי לממשק - להראות למה לא נכנסים.
        
        Parameters:
        -----------
        df : pd.DataFrame
            נתוני נרות עם אינדיקטורים
        symbol : str
            סימול המניה
            
        Returns:
        --------
        Dict
            ניתוח מלא של המניה
        """
        if len(df) < 20:
            return {
                "symbol": symbol,
                "status": "NOT_ENOUGH_DATA",
                "candles": len(df)
            }
        
        current = df.iloc[-1]
        
        # בדיקת קריטריונים
        criteria = {
            'above_ema_200': bool(current['close'] > current['ema_200']),
            'touched_keltner': bool(df['touched_keltner_upper'].iloc[-5:].any()),
            'high_volume': bool(current['volume'] >= self.min_volume),
            'sharp_pullback': is_sharp_pullback(df),
            'hammer_candle': is_hammer_candle(current),
        }
        
        # EMA הקרוב
        ema_name, ema_value, distance = get_nearest_ema(current, current['low'])
        
        score = sum(criteria.values())
        
        return {
            "symbol": symbol,
            "status": "ANALYZING",
            "current_price": float(current['close']),
            "volume": int(current['volume']),
            "criteria": criteria,
            "score": f"{score}/5",
            "nearest_ema": ema_name,
            "ema_distance": float(distance),
            "keltner_upper": float(current['keltner_upper']),
            "keltner_lower": float(current['keltner_lower']),
            "ema_200": float(current['ema_200']),
            "is_green_candle": bool(current['is_green']),
            "recommendation": "WATCH" if score >= 3 else "SKIP"
        }


# ==================================================
# Instance גלובלי
# ==================================================
signal_generator = SignalGenerator()