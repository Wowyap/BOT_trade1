"""
Interactive Brokers Connector
=============================
חיבור ל-IB Gateway לביצוע פעולות מסחר.

איך זה עובד?
-----------
1. IB Gateway רץ ומחכה לחיבורים בפורט 4002 (Paper) או 4001 (Live)
2. אנחנו מתחברים אליו עם ספריית ib_insync
3. דרך החיבור אנחנו יכולים:
   - לקבל נתוני שוק בזמן אמת
   - לשלוח פקודות קנייה/מכירה
   - לקבל מידע על החשבון והפוזיציות

מה זה ib_insync?
----------------
ספרייה שמפשטת את העבודה עם IB API.
ה-API המקורי של IB מסובך מאוד - ib_insync עוטף אותו
ונותן ממשק פשוט ונוח.
"""

import asyncio
from ib_insync import IB, Stock, MarketOrder, StopOrder, LimitOrder, Contract
from ib_insync import util
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime

from app.config import settings

# מאפשר להריץ ib_insync בתוך event loop קיים
import nest_asyncio
nest_asyncio.apply()

# Logger
logger = logging.getLogger(__name__)


class IBConnector:
    """
    מחלקה לניהול החיבור ל-Interactive Brokers.
    
    שימוש:
    ------
    connector = IBConnector()
    await connector.connect()
    
    # קבלת מידע על החשבון
    account_info = connector.get_account_summary()
    
    # קניית מניה
    order = await connector.buy_stock("AAPL", 10)
    
    # ניתוק
    connector.disconnect()
    """
    
    def __init__(self):
        """
        אתחול - יוצר את אובייקט החיבור.
        
        עדיין לא מתחברים כאן! רק מכינים את האובייקט.
        החיבור עצמו קורה ב-connect().
        """
        self.ib = IB()
        self.host = settings.ib_host
        self.port = settings.ib_port
        self.client_id = settings.ib_client_id
        self.connected = False
        
        logger.info(f"IBConnector initialized (host={self.host}, port={self.port})")
    
    async def connect(self) -> bool:
        """
        מתחבר ל-IB Gateway.
        
        Returns:
        --------
        bool
            True אם החיבור הצליח, False אם נכשל
            
        דוגמה:
        -------
        connector = IBConnector()
        success = await connector.connect()
        if success:
            print("Connected!")
        """
        if self.connected:
            logger.info("Already connected to IB")
            return True
        
        try:
            logger.info(f"Connecting to IB Gateway at {self.host}:{self.port}...")
            
            # מתחברים - זה יכול לקחת כמה שניות
            await asyncio.wait_for(
                self.ib.connectAsync(
                    host=self.host,
                    port=self.port,
                    clientId=self.client_id,
                    readonly=False  # אנחנו רוצים גם לסחור, לא רק לקרוא
                ),
                timeout=30  # מקסימום 30 שניות להתחברות
            )
            
            self.connected = True
            logger.info("✅ Successfully connected to IB Gateway!")
            
            # מדפיסים פרטי חשבון
            accounts = self.ib.managedAccounts()
            logger.info(f"📊 Managed accounts: {accounts}")
            
            return True
            
        except asyncio.TimeoutError:
            logger.error("❌ Connection timeout - IB Gateway not responding")
            return False
        except Exception as e:
            logger.error(f"❌ Failed to connect to IB: {e}")
            return False
    
    def disconnect(self):
        """מתנתק מ-IB Gateway."""
        if self.connected:
            self.ib.disconnect()
            self.connected = False
            logger.info("Disconnected from IB Gateway")
    
    def is_connected(self) -> bool:
        """בודק אם מחוברים."""
        return self.connected and self.ib.isConnected()
    
    # ==================================================
    # מידע על החשבון
    # ==================================================
    
    def get_account_summary(self) -> Dict[str, Any]:
        """
        מחזיר סיכום של החשבון.
        
        Returns:
        --------
        dict
            מידע על החשבון: יתרה, כוח קנייה, P&L וכו'
        """
        if not self.is_connected():
            return {"error": "Not connected to IB"}
        
        try:
            # מבקשים עדכון חשבון
            self.ib.reqAccountSummary()
            
            # ממתינים קצת לנתונים
            self.ib.sleep(1)
            
            summary = {}
            for item in self.ib.accountSummary():
                summary[item.tag] = {
                    "value": item.value,
                    "currency": item.currency
                }
            
            return summary
            
        except Exception as e:
            logger.error(f"Error getting account summary: {e}")
            return {"error": str(e)}
    
    def get_account_balance(self) -> float:
        """
        מחזיר את יתרת החשבון.
        
        Returns:
        --------
        float
            יתרה בדולרים
        """
        if not self.is_connected():
            return 0.0
        
        try:
            account_values = self.ib.accountValues()
            for av in account_values:
                if av.tag == "CashBalance" and av.currency == "USD":
                    return float(av.value)
            return 0.0
        except Exception as e:
            logger.error(f"Error getting balance: {e}")
            return 0.0
    
    def get_positions(self) -> List[Dict[str, Any]]:
        """
        מחזיר את כל הפוזיציות הפתוחות.
        
        Returns:
        --------
        list
            רשימת פוזיציות
        """
        if not self.is_connected():
            return []
        
        try:
            positions = []
            for pos in self.ib.positions():
                positions.append({
                    "symbol": pos.contract.symbol,
                    "shares": pos.position,
                    "avg_cost": pos.avgCost,
                    "market_value": pos.position * pos.avgCost,
                    "account": pos.account
                })
            return positions
        except Exception as e:
            logger.error(f"Error getting positions: {e}")
            return []
    
    # ==================================================
    # נתוני שוק
    # ==================================================
    
    async def get_stock_price(self, symbol: str) -> Optional[float]:
        """
        מחזיר את המחיר הנוכחי של מניה.
        
        Parameters:
        -----------
        symbol : str
            סימול המניה (למשל "AAPL")
            
        Returns:
        --------
        float or None
            המחיר, או None אם לא נמצא
        """
        if not self.is_connected():
            return None
        
        try:
            # יוצרים Contract למניה
            contract = Stock(symbol, "SMART", "USD")
            
            # מבקשים נתוני שוק
            self.ib.qualifyContracts(contract)
            ticker = self.ib.reqMktData(contract, "", False, False)
            
            # ממתינים לנתונים
            await asyncio.sleep(5)
            
            # מחזירים את המחיר האחרון
            price = ticker.last if ticker.last > 0 else ticker.close
            
            # מבטלים את המנוי לנתונים
            self.ib.cancelMktData(contract)
            
            return price if price > 0 else None
            
        except Exception as e:
            logger.error(f"Error getting price for {symbol}: {e}")
            return None
    
    async def get_stock_data(self, symbol: str) -> Dict[str, Any]:
        """
        מחזיר נתונים מורחבים על מניה.
        
        Parameters:
        -----------
        symbol : str
            סימול המניה
            
        Returns:
        --------
        dict
            נתוני המניה: מחיר, ווליום, bid, ask וכו'
        """
        if not self.is_connected():
            return {"error": "Not connected"}
        
        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)
            ticker = self.ib.reqMktData(contract, "", False, False)
            
            await asyncio.sleep(2)
            
            data = {
                "symbol": symbol,
                "last": ticker.last,
                "bid": ticker.bid,
                "ask": ticker.ask,
                "high": ticker.high,
                "low": ticker.low,
                "close": ticker.close,
                "volume": ticker.volume,
                "time": datetime.now().isoformat()
            }
            
            self.ib.cancelMktData(contract)
            return data
            
        except Exception as e:
            logger.error(f"Error getting data for {symbol}: {e}")
            return {"error": str(e)}
    
    # ==================================================
    # ביצוע עסקאות
    # ==================================================
    
    async def buy_stock(self, symbol: str, quantity: int) -> Dict[str, Any]:
        """
        קונה מניה (Market Order).
        
        Parameters:
        -----------
        symbol : str
            סימול המניה
        quantity : int
            כמות מניות לקנות
            
        Returns:
        --------
        dict
            פרטי ההזמנה
        """
        if not self.is_connected():
            return {"error": "Not connected"}
        
        try:
            # יוצרים Contract
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)
            
            # יוצרים Market Order לקנייה
            order = MarketOrder("BUY", quantity)
            
            # שולחים את ההזמנה
            trade = self.ib.placeOrder(contract, order)
            
            # ממתינים שההזמנה תתמלא
            await asyncio.sleep(2)
            
            logger.info(f"✅ Buy order placed: {symbol} x {quantity}")
            
            return {
                "symbol": symbol,
                "action": "BUY",
                "quantity": quantity,
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status
            }
            
        except Exception as e:
            logger.error(f"Error buying {symbol}: {e}")
            return {"error": str(e)}
    
    async def sell_stock(self, symbol: str, quantity: int) -> Dict[str, Any]:
        """
        מוכר מניה (Market Order).
        
        Parameters:
        -----------
        symbol : str
            סימול המניה
        quantity : int
            כמות מניות למכור
            
        Returns:
        --------
        dict
            פרטי ההזמנה
        """
        if not self.is_connected():
            return {"error": "Not connected"}
        
        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)
            
            order = MarketOrder("SELL", quantity)
            trade = self.ib.placeOrder(contract, order)
            
            await asyncio.sleep(2)
            
            logger.info(f"✅ Sell order placed: {symbol} x {quantity}")
            
            return {
                "symbol": symbol,
                "action": "SELL",
                "quantity": quantity,
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status
            }
            
        except Exception as e:
            logger.error(f"Error selling {symbol}: {e}")
            return {"error": str(e)}
    
    async def place_stop_loss(self, symbol: str, quantity: int, stop_price: float) -> Dict[str, Any]:
        """
        שם Stop Loss Order.
        
        Parameters:
        -----------
        symbol : str
            סימול המניה
        quantity : int
            כמות מניות
        stop_price : float
            מחיר ה-Stop
            
        Returns:
        --------
        dict
            פרטי ההזמנה
        """
        if not self.is_connected():
            return {"error": "Not connected"}
        
        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)
            
            # Stop Order למכירה כשהמחיר יורד
            order = StopOrder("SELL", quantity, stop_price)
            trade = self.ib.placeOrder(contract, order)
            
            await asyncio.sleep(1)
            
            logger.info(f"✅ Stop Loss placed: {symbol} @ ${stop_price}")
            
            return {
                "symbol": symbol,
                "action": "STOP_LOSS",
                "quantity": quantity,
                "stop_price": stop_price,
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status
            }
            
        except Exception as e:
            logger.error(f"Error placing stop loss for {symbol}: {e}")
            return {"error": str(e)}
    
    async def cancel_order(self, order_id: int) -> bool:
        """
        מבטל הזמנה.
        
        Parameters:
        -----------
        order_id : int
            מזהה ההזמנה לביטול
            
        Returns:
        --------
        bool
            True אם בוטל בהצלחה
        """
        if not self.is_connected():

            return False
        
        try:
            # מוצאים את ההזמנה
            for trade in self.ib.openTrades():
                if trade.order.orderId == order_id:
                    self.ib.cancelOrder(trade.order)
                    logger.info(f"✅ Order {order_id} cancelled")
                    return True
            
            logger.warning(f"Order {order_id} not found")
            return False
            
        except Exception as e:
            logger.error(f"Error cancelling order {order_id}: {e}")
            return False


# ==================================================
# Instance גלובלי
# ==================================================
ib_connector = IBConnector()