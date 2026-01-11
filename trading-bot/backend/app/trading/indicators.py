"""
Technical Indicators
====================
חישוב אינדיקטורים טכניים לאסטרטגיה.

האינדיקטורים שלנו:
------------------
1. Keltner Channels - תעלות שמראות תנודתיות
2. EMA (Exponential Moving Average) - ממוצעים נעים
3. Volume - נפח מסחר

מה זה DataFrame?
----------------
DataFrame זה כמו טבלת אקסל ב-Python.
כל שורה = נר (דקה אחת)
כל עמודה = מידע (מחיר פתיחה, סגירה, ווליום וכו')

דוגמה:
                     open    high     low   close   volume
2024-01-15 10:00    15.50   15.80   15.40   15.70   125000
2024-01-15 10:01    15.70   15.90   15.65   15.85   98000
2024-01-15 10:02    15.85   16.00   15.80   15.95   156000
"""

import pandas as pd
import numpy as np
from typing import Dict, Tuple, Optional
import logging

from app.config import settings

logger = logging.getLogger(__name__)


def calculate_ema(data: pd.Series, period: int) -> pd.Series:
    """
    מחשב EMA (Exponential Moving Average).
    
    מה זה EMA?
    ----------
    ממוצע נע שנותן משקל גבוה יותר לנתונים האחרונים.
    יותר "מגיב" משינויים מ-SMA (Simple Moving Average).
    
    Parameters:
    -----------
    data : pd.Series
        סדרת מחירים (בדרך כלל מחיר סגירה)
    period : int
        תקופת הממוצע (למשל 20 = 20 נרות אחרונים)
        
    Returns:
    --------
    pd.Series
        סדרת ערכי ה-EMA
        
    דוגמה:
    -------
    ema_20 = calculate_ema(df['close'], 20)
    """
    return data.ewm(span=period, adjust=False).mean()


def calculate_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """
    מחשב ATR (Average True Range).
    
    מה זה ATR?
    ----------
    מדד לתנודתיות. ככל ש-ATR גבוה יותר, המניה יותר תנודתית.
    משמש לחישוב Keltner Channels.
    
    True Range = המקסימום מבין:
    1. High - Low (הטווח של הנר הנוכחי)
    2. |High - Previous Close| (פער מלמעלה)
    3. |Low - Previous Close| (פער מלמטה)
    
    Parameters:
    -----------
    high : pd.Series
        מחירי High
    low : pd.Series
        מחירי Low
    close : pd.Series
        מחירי סגירה
    period : int
        תקופת הממוצע (ברירת מחדל 14)
        
    Returns:
    --------
    pd.Series
        ערכי ATR
    """
    # מחיר סגירה קודם
    prev_close = close.shift(1)
    
    # שלושת האפשרויות ל-True Range
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    
    # True Range = המקסימום
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # ATR = ממוצע נע של True Range
    atr = true_range.ewm(span=period, adjust=False).mean()
    
    return atr


def calculate_keltner_channels(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    length: int = 20,
    multiplier: float = 4.0
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    מחשב Keltner Channels.
    
    מה זה Keltner Channels?
    -----------------------
    שלוש רצועות מסביב למחיר:
    - רצועה עליונה (Upper) = EMA + (ATR × multiplier)
    - רצועה אמצעית (Middle) = EMA
    - רצועה תחתונה (Lower) = EMA - (ATR × multiplier)
    
    כשהמחיר נוגע ברצועה העליונה = תנועה חזקה למעלה (מומנטום)
    כשהמחיר נוגע ברצועה התחתונה = תנועה חזקה למטה
    
    Parameters:
    -----------
    high : pd.Series
        מחירי High
    low : pd.Series
        מחירי Low
    close : pd.Series
        מחירי סגירה
    length : int
        אורך ה-EMA (ברירת מחדל 20)
    multiplier : float
        מכפיל ה-ATR (ברירת מחדל 4.0)
        
    Returns:
    --------
    Tuple[pd.Series, pd.Series, pd.Series]
        (upper, middle, lower) - שלוש הרצועות
        
    דוגמה:
    -------
    upper, middle, lower = calculate_keltner_channels(
        df['high'], df['low'], df['close'],
        length=20, multiplier=4.0
    )
    """
    # רצועה אמצעית = EMA של מחיר הסגירה
    middle = calculate_ema(close, length)
    
    # ATR לחישוב רוחב התעלות
    atr = calculate_atr(high, low, close, length)
    
    # רצועות עליונה ותחתונה
    upper = middle + (atr * multiplier)
    lower = middle - (atr * multiplier)
    
    return upper, middle, lower


def calculate_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    מחשב את כל האינדיקטורים על DataFrame של נרות.
    
    זו הפונקציה הראשית שמקבלת נתוני נרות ומחזירה
    את כל האינדיקטורים שצריך לאסטרטגיה.
    
    Parameters:
    -----------
    df : pd.DataFrame
        DataFrame עם עמודות: open, high, low, close, volume
        
    Returns:
    --------
    pd.DataFrame
        אותו DataFrame עם עמודות נוספות לאינדיקטורים
        
    דוגמה:
    -------
    df = get_candles("AAPL", "1 min", 100)
    df = calculate_all_indicators(df)
    print(df['ema_20'].iloc[-1])  # EMA 20 של הנר האחרון
    """
    # עותק כדי לא לשנות את המקור
    df = df.copy()
    
    # --------------------------------------------------
    # Keltner Channels
    # --------------------------------------------------
    df['keltner_upper'], df['keltner_middle'], df['keltner_lower'] = calculate_keltner_channels(
        df['high'],
        df['low'],
        df['close'],
        length=settings.keltner_length,
        multiplier=settings.keltner_multiplier
    )
    
    # --------------------------------------------------
    # EMAs - ממוצעים נעים
    # --------------------------------------------------
    df['ema_5'] = calculate_ema(df['close'], settings.ema_fast)      # EMA 5 - סגול
    df['ema_10'] = calculate_ema(df['close'], settings.ema_medium)   # EMA 10 - צהוב
    df['ema_20'] = calculate_ema(df['close'], settings.ema_slow)     # EMA 20 - כחול
    df['ema_50'] = calculate_ema(df['close'], settings.ema_trend)    # EMA 50 - תכלת
    df['ema_200'] = calculate_ema(df['close'], settings.ema_major)   # EMA 200 - כתום
    
    # --------------------------------------------------
    # מידע נוסף שימושי
    # --------------------------------------------------
    
    # האם המחיר מעל EMA 200? (מגמת עלייה)
    df['above_ema_200'] = df['close'] > df['ema_200']
    
    # האם נגענו ב-Keltner העליון?
    df['touched_keltner_upper'] = df['high'] >= df['keltner_upper']
    
    # האם נגענו ב-Keltner התחתון?
    df['touched_keltner_lower'] = df['low'] <= df['keltner_lower']
    
    # גודל הנר (לזיהוי נרות גדולים)
    df['candle_body'] = abs(df['close'] - df['open'])
    df['candle_range'] = df['high'] - df['low']
    
    # פטיל תחתון (לזיהוי נר פטיש)
    df['lower_wick'] = df[['open', 'close']].min(axis=1) - df['low']
    
    # פטיל עליון
    df['upper_wick'] = df['high'] - df[['open', 'close']].max(axis=1)
    
    # האם זה נר ירוק (עולה)?
    df['is_green'] = df['close'] > df['open']
    
    # שינוי באחוזים מהנר הקודם
    df['change_percent'] = (df['close'] - df['close'].shift(1)) / df['close'].shift(1) * 100
    
    return df


def is_hammer_candle(row: pd.Series, min_wick_ratio: float = 2.0) -> bool:
    """
    בודק אם נר הוא "נר פטיש" (Hammer).
    
    מה זה נר פטיש?
    --------------
    נר עם פטיל תחתון ארוך וגוף קטן.
    מראה שהמוכרים ניסו להוריד את המחיר, אבל הקונים החזירו אותו.
    זה סימן חיובי - אפשרי היפוך למעלה.
    
    מאפיינים:
    - פטיל תחתון >= 2× גודל הגוף
    - פטיל עליון קטן (או אין)
    - עדיף נר ירוק
    
    Parameters:
    -----------
    row : pd.Series
        שורה מה-DataFrame (נר אחד)
    min_wick_ratio : float
        יחס מינימלי בין פטיל תחתון לגוף
        
    Returns:
    --------
    bool
        True אם זה נר פטיש
    """
    body = abs(row['close'] - row['open'])
    lower_wick = min(row['open'], row['close']) - row['low']
    upper_wick = row['high'] - max(row['open'], row['close'])
    
    # אם אין גוף (דוג'י), לא נר פטיש
    if body == 0:
        return False
    
    # פטיל תחתון צריך להיות לפחות פי 2 מהגוף
    wick_ratio = lower_wick / body
    
    # פטיל עליון צריך להיות קטן
    upper_wick_small = upper_wick < body
    
    return wick_ratio >= min_wick_ratio and upper_wick_small


def is_sharp_pullback(df: pd.DataFrame, lookback: int = 3, min_drop_percent: float = 1.0) -> bool:
    """
    בודק אם הייתה ירידה חדה ("כמו סכין").
    
    מה זו ירידה חדה?
    ----------------
    מהתמלול: "ברגע שזה ירד מהר כמו סכין אז אנחנו מחכים"
    זה אומר שהמחיר ירד מהר בנרות בודדים, לא דשדוש איטי.
    
    Parameters:
    -----------
    df : pd.DataFrame
        נתוני נרות (צריך לפחות lookback נרות)
    lookback : int
        כמה נרות אחורה לבדוק
    min_drop_percent : float
        אחוז ירידה מינימלי
        
    Returns:
    --------
    bool
        True אם הייתה ירידה חדה
    """
    if len(df) < lookback + 1:
        return False
    
    # המחיר הגבוה האחרון (לפני הירידה)
    recent_high = df['high'].iloc[-(lookback+1):-1].max()
    
    # המחיר הנוכחי
    current_low = df['low'].iloc[-1]
    
    # אחוז הירידה
    drop_percent = (recent_high - current_low) / recent_high * 100
    
    # בודקים גם שרוב הנרות אדומים (ירידה רצופה)
    recent_candles = df.iloc[-lookback:]
    red_candles = (recent_candles['close'] < recent_candles['open']).sum()
    
    return drop_percent >= min_drop_percent and red_candles >= lookback - 1


def get_nearest_ema(row: pd.Series, price: float) -> Tuple[str, float, float]:
    """
    מוצא את ה-EMA הקרוב ביותר למחיר.
    
    Parameters:
    -----------
    row : pd.Series
        שורה מה-DataFrame עם ערכי EMA
    price : float
        המחיר לבדיקה (בדרך כלל Low של הנר)
        
    Returns:
    --------
    Tuple[str, float, float]
        (שם ה-EMA, ערך ה-EMA, המרחק)
        
    דוגמה:
    -------
    ema_name, ema_value, distance = get_nearest_ema(row, row['low'])
    # ('ema_20', 15.50, 0.05)
    """
    emas = {
        'ema_5': row['ema_5'],
        'ema_10': row['ema_10'],
        'ema_20': row['ema_20'],
        'ema_50': row['ema_50'],
    }
    
    nearest_name = None
    nearest_value = None
    min_distance = float('inf')
    
    for name, value in emas.items():
        distance = abs(price - value)
        if distance < min_distance:
            min_distance = distance
            nearest_name = name
            nearest_value = value
    
    return nearest_name, nearest_value, min_distance


# ==================================================
# פונקציה לבדיקה
# ==================================================

def create_sample_data(num_candles: int = 100) -> pd.DataFrame:
    """
    יוצר נתוני דמה לבדיקה.
    
    Parameters:
    -----------
    num_candles : int
        כמה נרות ליצור
        
    Returns:
    --------
    pd.DataFrame
        נתוני נרות מדומים
    """
    np.random.seed(42)  # לתוצאות עקביות
    
    # מחיר התחלתי
    base_price = 10.0
    
    # יוצרים תנועות אקראיות
    changes = np.random.randn(num_candles) * 0.5  # שינויים אקראיים
    prices = base_price + np.cumsum(changes)  # מחירי סגירה
    
    # יוצרים OHLCV
    data = {
        'open': prices + np.random.randn(num_candles) * 0.1,
        'high': prices + abs(np.random.randn(num_candles) * 0.2),
        'low': prices - abs(np.random.randn(num_candles) * 0.2),
        'close': prices,
        'volume': np.random.randint(50000, 200000, num_candles)
    }
    
    df = pd.DataFrame(data)
    
    # מוודאים ש-high הכי גבוה ו-low הכי נמוך
    df['high'] = df[['open', 'high', 'close']].max(axis=1)
    df['low'] = df[['open', 'low', 'close']].min(axis=1)
    
    return df