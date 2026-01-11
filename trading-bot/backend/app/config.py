"""
Configuration Management
========================
קובץ זה אחראי על קריאת כל ההגדרות מקובץ .env
ומספק אותן לשאר האפליקציה בצורה מסודרת.
"""

from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """
    הגדרות האפליקציה.
    
    pydantic-settings קורא אוטומטית מ-environment variables
    ומ-.env file ומוודא שהערכים תקינים.
    """
    
    # ==========================================
    # Interactive Brokers
    # ==========================================
    
    ib_host: str = "ib-gateway"
    # כתובת ה-IB Gateway
    # "ib-gateway" = שם ה-service ב-docker-compose
    # Docker יודע לתרגם את זה לכתובת IP פנימית
    
    ib_port: int = 4002
    # פורט: 4002 = Paper Trading, 4001 = Live
    
    ib_client_id: int = 1
    # מזהה ייחודי לחיבור - משאירים 1
    
    # ==========================================
    # Telegram
    # ==========================================
    
    telegram_token: str
    # הטוקן של הבוט - חובה!
    
    telegram_chat_id: str
    # מזהה הצ'אט שאליו לשלוח הודעות
    
    # ==========================================
    # Trading Settings - הגדרות מסחר
    # ==========================================
    
    max_positions: int = 3
    # מקסימום פוזיציות פתוחות במקביל
    
    position_size: float = 1000.0
    # סכום בדולרים לכל פוזיציה
    
    default_stop_loss: float = 5.0
    # Stop Loss ברירת מחדל באחוזים
    
    max_stop_loss: float = 15.0
    # Stop Loss מקסימלי באחוזים
    
    default_take_profit: float = 10.0
    # Take Profit ברירת מחדל באחוזים
    
    daily_loss_limit: float = 300.0
    # הפסד יומי מקסימלי בדולרים
    # אחרי זה הבוט עוצר למנוע הפסדים נוספים
    
    # ==========================================
    # Strategy Settings - הגדרות אסטרטגיה
    # ==========================================
    
    keltner_length: int = 20
    # אורך Keltner Channels
    
    keltner_multiplier: float = 4.0
    # מכפיל Keltner Channels
    
    ema_fast: int = 5
    # EMA מהיר
    
    ema_medium: int = 10
    # EMA בינוני
    
    ema_slow: int = 20
    # EMA איטי (גם אמצע Keltner)
    
    ema_trend: int = 50
    # EMA מגמה
    
    ema_major: int = 200
    # EMA ראשי - לקביעת מגמה כללית
    
    min_volume: int = 80000
    # ווליום מינימלי לנר דקתי
    
    # ==========================================
    # Scanner Settings - הגדרות סקרינר
    # ==========================================
    
    scan_interval_seconds: int = 30
    # כל כמה שניות לסרוק מניות חדשות
    
    min_price: float = 0.5
    # מחיר מינימלי למניה
    
    max_price: float = 20.0
    # מחיר מקסימלי למניה
    
    min_daily_volume: int = 500000
    # ווליום יומי מינימלי
    
    # ==========================================
    # Application Settings
    # ==========================================
    
    debug: bool = True
    # מצב פיתוח - לוגים מפורטים יותר
    
    log_level: str = "INFO"
    # רמת לוגים: DEBUG, INFO, WARNING, ERROR
    
# ==========================================
    # Trading Hours Settings - הגדרות שעות מסחר
    # ==========================================
    
    trading_hours_mode: str = "extended"
    # regular = רק שעות רגילות (9:30-16:00 NY)
    # extended = כולל פרה/אפטר מרקט (4:00-20:00 NY)
    # all = 24/7 (לא מומלץ - רוב המניות לא נסחרות)
    
    use_limit_orders_outside_rth: bool = True
    # האם להשתמש ב-Limit Orders מחוץ לשעות רגילות
    # True = Limit Orders בפרה/אפטר מרקט (מומלץ!)
    # False = Market Orders (לא יעבוד בשעות מורחבות)
    
    limit_order_offset_percent: float = 0.5
    # כמה אחוז מעל/מתחת למחיר לשים את ה-Limit
    # לקנייה: מחיר + 0.5%
    # למכירה: מחיר - 0.5%

    class Config:
        """הגדרות ל-pydantic"""
        env_file = ".env"
        # קורא מקובץ .env
        
        env_file_encoding = "utf-8"
        # קידוד הקובץ
        
        case_sensitive = False
        # לא רגיש לאותיות גדולות/קטנות
        # IB_HOST = ib_host = iB_hOsT


# יוצרים instance אחד שישמש את כל האפליקציה
settings = Settings()