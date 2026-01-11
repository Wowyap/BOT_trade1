"""
Telegram Notifier
=================
שליחת התראות לטלגרם.
"""

import httpx
import logging
from datetime import datetime
from app.config import settings

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """מחלקה לשליחת הודעות לטלגרם."""
    
    def __init__(self):
        self.token = settings.telegram_token
        self.chat_id = settings.telegram_chat_id
        self.base_url = f"https://api.telegram.org/bot{self.token}"
        self.enabled = bool(self.token and self.chat_id)
        
        if self.enabled:
            logger.info("Telegram notifier initialized")
        else:
            logger.warning("Telegram notifier disabled - missing token or chat_id")
    
    async def send_message(self, message: str) -> bool:
        """שולח הודעה לטלגרם."""
        if not self.enabled:
            logger.warning("Telegram is disabled")
            return False
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/sendMessage",
                    json={
                        "chat_id": self.chat_id,
                        "text": message,
                        "parse_mode": "Markdown"
                    },
                    timeout=10
                )
                
                if response.status_code == 200:
                    logger.info("Telegram message sent successfully")
                    return True
                else:
                    logger.error(f"Telegram error: {response.text}")
                    return False
                    
        except Exception as e:
            logger.error(f"Error sending Telegram message: {e}")
            return False
    
    async def notify_bot_started(self):
        """שולח התראה שהבוט התחיל."""
        message = f"""
🤖 *הבוט הופעל!*

⏰ זמן: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
📊 מקסימום פוזיציות: {settings.max_positions}
💰 גודל פוזיציה: ${settings.position_size}
🛑 Stop Loss: {settings.default_stop_loss}%
🎯 Take Profit: {settings.default_take_profit}%
"""
        await self.send_message(message)
    
    async def notify_bot_stopped(self):
        """שולח התראה שהבוט נעצר."""
        message = f"""
🛑 *הבוט נעצר*

⏰ זמן: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
        await self.send_message(message)
    
    async def notify_entry_signal(
        self,
        symbol: str,
        price: float,
        stop_loss: float,
        take_profit: float,
        score: int = 0
    ):
        """שולח התראה על איתות כניסה."""
        message = f"""
🎯 *איתות כניסה!*

📊 סימול: `{symbol}`
💰 מחיר: ${price:.2f}
🛑 Stop Loss: ${stop_loss:.2f}
🎯 Take Profit: ${take_profit:.2f}
⭐ ציון: {score}/100

⏰ זמן: {datetime.now().strftime('%H:%M:%S')}
"""
        await self.send_message(message)
    
    async def notify_position_opened(
        self,
        symbol: str,
        shares: int,
        price: float,
        stop_loss: float,
        take_profit: float
    ):
        """שולח התראה על פתיחת פוזיציה."""
        message = f"""
✅ *פוזיציה נפתחה!*

📊 סימול: `{symbol}`
📈 כמות: {shares}
💰 מחיר כניסה: ${price:.2f}
🛑 Stop Loss: ${stop_loss:.2f}
🎯 Take Profit: ${take_profit:.2f}
💵 סה"כ: ${shares * price:.2f}

⏰ זמן: {datetime.now().strftime('%H:%M:%S')}
"""
        await self.send_message(message)
    
    async def notify_position_closed(
        self,
        symbol: str,
        entry_price: float,
        exit_price: float,
        pnl: float,
        reason: str
    ):
        """שולח התראה על סגירת פוזיציה."""
        emoji = "🟢" if pnl >= 0 else "🔴"
        message = f"""
{emoji} *פוזיציה נסגרה!*

📊 סימול: `{symbol}`
💰 מחיר כניסה: ${entry_price:.2f}
💰 מחיר יציאה: ${exit_price:.2f}
{emoji} רווח/הפסד: ${pnl:.2f}
📝 סיבה: {reason}

⏰ זמן: {datetime.now().strftime('%H:%M:%S')}
"""
        await self.send_message(message)
    
    async def notify_daily_summary(
        self,
        total_trades: int,
        winning_trades: int,
        total_pnl: float
    ):
        """שולח סיכום יומי."""
        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
        emoji = "🟢" if total_pnl >= 0 else "🔴"
        
        message = f"""
📊 *סיכום יומי*

📈 סה"כ עסקאות: {total_trades}
✅ עסקאות מוצלחות: {winning_trades}
📊 אחוז הצלחה: {win_rate:.1f}%
{emoji} רווח/הפסד: ${total_pnl:.2f}

⏰ תאריך: {datetime.now().strftime('%Y-%m-%d')}
"""
        await self.send_message(message)
    
    async def notify_error(self, error_message: str):
        """שולח התראה על שגיאה."""
        message = f"""
⚠️ *Error Alert*

{error_message}

⏰ Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
        await self.send_message(message)


# Instance גלובלי
telegram_notifier = TelegramNotifier()