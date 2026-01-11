"""
Interactive Brokers Connector
=============================
חיבור ל-IB Gateway וביצוע פעולות מסחר.
"""

import asyncio
from ib_insync import IB, Stock, MarketOrder, StopOrder, LimitOrder, Contract, ScannerSubscription, Order
from ib_insync import util
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, time
import pytz

from app.config import settings

import nest_asyncio
nest_asyncio.apply()

logger = logging.getLogger(__name__)

# Timezone
NY_TZ = pytz.timezone('America/New_York')


class IBConnector:
    """מחלקה לניהול החיבור ל-Interactive Brokers."""

    def __init__(self):
        self.ib = IB()
        self.host = settings.ib_host
        self.port = settings.ib_port
        self.client_id = settings.ib_client_id
        self.connected = False
        logger.info(f"IBConnector initialized (host={self.host}, port={self.port})")

    async def connect(self) -> bool:
        """מתחבר ל-IB Gateway."""
        if self.connected and self.ib.isConnected():
            logger.info("Already connected to IB")
            return True

        try:
            logger.info(f"Connecting to IB Gateway at {self.host}:{self.port}...")
            await asyncio.wait_for(
                self.ib.connectAsync(
                    host=self.host,
                    port=self.port,
                    clientId=self.client_id,
                    readonly=False
                ),
                timeout=30
            )
            self.connected = True
            logger.info("✅ Successfully connected to IB Gateway!")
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
    # בדיקת שעות מסחר
    # ==================================================
    
    def is_market_hours(self) -> bool:
        """בודק אם אנחנו בשעות מסחר רגילות (9:30-16:00 NY)."""
        ny_now = datetime.now(NY_TZ)
        current_time = ny_now.time()
        
        market_open = time(9, 30)
        market_close = time(16, 0)
        
        # בדיקה אם יום עבודה
        if ny_now.weekday() >= 5:
            return False
        
        return market_open <= current_time <= market_close
    
    def is_extended_hours(self) -> bool:
        """בודק אם אנחנו בשעות מסחר מורחבות (4:00-20:00 NY)."""
        ny_now = datetime.now(NY_TZ)
        current_time = ny_now.time()
        
        extended_open = time(4, 0)
        extended_close = time(20, 0)
        
        if ny_now.weekday() >= 5:
            return False
        
        return extended_open <= current_time <= extended_close
    
    def get_order_type_for_current_time(self) -> str:
        """מחזיר את סוג הפקודה המתאים לשעה הנוכחית."""
        if self.is_market_hours():
            return "MARKET"
        else:
            return "LIMIT"
    
    def get_ny_time(self) -> datetime:
        """מחזיר את השעה הנוכחית בניו יורק."""
        return datetime.now(NY_TZ)

    # ==================================================
    # מידע על החשבון
    # ==================================================

    def get_account_summary(self) -> Dict[str, Any]:
        """מחזיר סיכום של החשבון."""
        if not self.is_connected():
            return {"error": "Not connected to IB"}

        try:
            self.ib.reqAccountSummary()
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
        """מחזיר את יתרת החשבון."""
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
        """מחזיר את כל הפוזיציות הפתוחות."""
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
    # סריקת שוק
    # ==================================================

    async def scan_top_gainers(self, min_price: float = 0.5, max_price: float = 20.0) -> List[str]:
        """סורק מניות עם עליות חזקות (Top Gainers)."""
        if not self.is_connected():
            return []

        try:
            scanner = ScannerSubscription(
                instrument='STK',
                locationCode='STK.US.MAJOR',
                scanCode='TOP_PERC_GAIN',
                abovePrice=min_price,
                belowPrice=max_price,
                aboveVolume=100000,
                numberOfRows=25
            )

            results = self.ib.reqScannerData(scanner)
            await asyncio.sleep(2)

            symbols = []
            for item in results:
                symbol = item.contractDetails.contract.symbol
                symbols.append(symbol)
                logger.info(f"Scanner found: {symbol}")

            logger.info(f"🔍 Scanner found {len(symbols)} stocks")
            return symbols

        except Exception as e:
            logger.error(f"Error in scanner: {e}")
            return []

    async def scan_high_volume(self, min_price: float = 0.5, max_price: float = 20.0) -> List[str]:
        """סורק מניות עם ווליום גבוה."""
        if not self.is_connected():
            return []

        try:
            scanner = ScannerSubscription(
                instrument='STK',
                locationCode='STK.US.MAJOR',
                scanCode='HOT_BY_VOLUME',
                abovePrice=min_price,
                belowPrice=max_price,
                aboveVolume=500000,
                numberOfRows=25
            )

            results = self.ib.reqScannerData(scanner)
            await asyncio.sleep(2)

            symbols = []
            for item in results:
                symbol = item.contractDetails.contract.symbol
                symbols.append(symbol)

            logger.info(f"🔍 Volume scanner found {len(symbols)} stocks")
            return symbols

        except Exception as e:
            logger.error(f"Error in volume scanner: {e}")
            return []

    # ==================================================
    # נתוני שוק
    # ==================================================

    async def get_stock_price(self, symbol: str) -> Optional[float]:
        """מחזיר את המחיר הנוכחי של מניה."""
        if not self.is_connected():
            return None

        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            bars = self.ib.reqHistoricalData(
                contract,
                endDateTime='',
                durationStr='1 D',
                barSizeSetting='1 min',
                whatToShow='TRADES',
                useRTH=False,  # כולל שעות מורחבות
                keepUpToDate=False
            )

            await asyncio.sleep(2)

            price = None
            if bars and len(bars) > 0:
                price = bars[-1].close
                logger.debug(f"Price for {symbol}: {price}")

            return price

        except Exception as e:
            logger.error(f"Error getting price for {symbol}: {e}")
            return None

    async def get_stock_data(self, symbol: str) -> Dict[str, Any]:
        """מחזיר נתונים מורחבים על מניה."""
        if not self.is_connected():
            return {"error": "Not connected"}

        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            bars = self.ib.reqHistoricalData(
                contract,
                endDateTime='',
                durationStr='1 D',
                barSizeSetting='1 min',
                whatToShow='TRADES',
                useRTH=False,
                keepUpToDate=False
            )

            await asyncio.sleep(2)

            if bars and len(bars) > 0:
                last_bar = bars[-1]
                data = {
                    "symbol": symbol,
                    "last": last_bar.close,
                    "open": last_bar.open,
                    "high": last_bar.high,
                    "low": last_bar.low,
                    "close": last_bar.close,
                    "volume": last_bar.volume,
                    "time": str(last_bar.date)
                }
            else:
                data = {"symbol": symbol, "error": "No data"}

            return data

        except Exception as e:
            logger.error(f"Error getting data for {symbol}: {e}")
            return {"error": str(e)}

    async def get_historical_bars(self, symbol: str, duration: str = '2 D', bar_size: str = '1 min') -> List[Dict]:
        """מחזיר נרות היסטוריים למניה."""
        if not self.is_connected():
            return []

        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            bars = self.ib.reqHistoricalData(
                contract,
                endDateTime='',
                durationStr=duration,
                barSizeSetting=bar_size,
                whatToShow='TRADES',
                useRTH=False,
                keepUpToDate=False
            )

            await asyncio.sleep(2)

            result = []
            for bar in bars:
                result.append({
                    "date": str(bar.date),
                    "open": bar.open,
                    "high": bar.high,
                    "low": bar.low,
                    "close": bar.close,
                    "volume": bar.volume
                })

            logger.info(f"Got {len(result)} bars for {symbol}")
            return result

        except Exception as e:
            logger.error(f"Error getting historical bars for {symbol}: {e}")
            return []

    # ==================================================
    # ביצוע עסקאות
    # ==================================================

    async def buy_stock(self, symbol: str, quantity: int, limit_price: float = None) -> Dict[str, Any]:
        """
        קונה מניה.
        בשעות מסחר רגילות - Market Order
        בשעות מורחבות - Limit Order
        """
        if not self.is_connected():
            return {"error": "Not connected"}

        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)
            
            use_market = self.is_market_hours()
            
            if use_market:
                order = MarketOrder("BUY", quantity)
                order.outsideRth = False
                order_type = "MARKET"
                logger.info(f"📥 Placing MARKET BUY: {symbol} x {quantity}")
            else:
                # שעות מורחבות - Limit Order
                if limit_price is None:
                    current_price = await self.get_stock_price(symbol)
                    if current_price:
                        limit_price = round(current_price * 1.005, 2)
                    else:
                        return {"error": "Could not get price for limit order"}
                
                order = LimitOrder("BUY", quantity, limit_price)
                order.outsideRth = True
                order.tif = "DAY"
                order_type = "LIMIT"
                logger.info(f"📥 Placing LIMIT BUY: {symbol} x {quantity} @ ${limit_price}")
            
            trade = self.ib.placeOrder(contract, order)
            await asyncio.sleep(2)
            
            logger.info(f"✅ Buy order placed: {symbol} x {quantity} ({order_type})")
            
            return {
                "symbol": symbol,
                "action": "BUY",
                "quantity": quantity,
                "order_type": order_type,
                "limit_price": limit_price,
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status
            }

        except Exception as e:
            logger.error(f"Error buying {symbol}: {e}")
            return {"error": str(e)}

    async def sell_stock(self, symbol: str, quantity: int, limit_price: float = None) -> Dict[str, Any]:
        """
        מוכר מניה.
        בשעות מסחר רגילות - Market Order
        בשעות מורחבות - Limit Order
        """
        if not self.is_connected():
            return {"error": "Not connected"}

        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)
            
            use_market = self.is_market_hours()
            
            if use_market:
                order = MarketOrder("SELL", quantity)
                order.outsideRth = False
                order_type = "MARKET"
                logger.info(f"📤 Placing MARKET SELL: {symbol} x {quantity}")
            else:
                if limit_price is None:
                    current_price = await self.get_stock_price(symbol)
                    if current_price:
                        limit_price = round(current_price * 0.995, 2)
                    else:
                        return {"error": "Could not get price for limit order"}
                
                order = LimitOrder("SELL", quantity, limit_price)
                order.outsideRth = True
                order.tif = "DAY"
                order_type = "LIMIT"
                logger.info(f"📤 Placing LIMIT SELL: {symbol} x {quantity} @ ${limit_price}")
            
            trade = self.ib.placeOrder(contract, order)
            await asyncio.sleep(2)
            
            logger.info(f"✅ Sell order placed: {symbol} x {quantity} ({order_type})")
            
            return {
                "symbol": symbol,
                "action": "SELL",
                "quantity": quantity,
                "order_type": order_type,
                "limit_price": limit_price,
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status
            }

        except Exception as e:
            logger.error(f"Error selling {symbol}: {e}")
            return {"error": str(e)}

    async def place_stop_loss(self, symbol: str, quantity: int, stop_price: float) -> Dict[str, Any]:
        """
        שם Stop Loss Order.
        בשעות מורחבות משתמש ב-Stop Limit במקום Stop Market.
        """
        if not self.is_connected():
            return {"error": "Not connected"}

        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)
            
            if self.is_market_hours():
                order = StopOrder("SELL", quantity, stop_price)
                order.outsideRth = False
                order_type = "STOP"
                logger.info(f"🛑 Placing STOP MARKET: {symbol} @ ${stop_price}")
            else:
                limit_price = round(stop_price * 0.99, 2)
                order = Order()
                order.action = "SELL"
                order.totalQuantity = quantity
                order.orderType = "STP LMT"
                order.auxPrice = stop_price
                order.lmtPrice = limit_price
                order.outsideRth = True
                order.tif = "DAY"
                order_type = "STOP LIMIT"
                logger.info(f"🛑 Placing STOP LIMIT: {symbol} Stop=${stop_price} Limit=${limit_price}")
            
            trade = self.ib.placeOrder(contract, order)
            await asyncio.sleep(1)
            
            logger.info(f"✅ Stop Loss placed: {symbol} @ ${stop_price}")
            
            return {
                "symbol": symbol,
                "action": "STOP_LOSS",
                "quantity": quantity,
                "stop_price": stop_price,
                "order_type": order_type,
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status
            }

        except Exception as e:
            logger.error(f"Error placing stop loss for {symbol}: {e}")
            return {"error": str(e)}

    async def place_limit_order(self, symbol: str, action: str, quantity: int, limit_price: float) -> Dict[str, Any]:
        """שם Limit Order."""
        if not self.is_connected():
            return {"error": "Not connected"}

        try:
            contract = Stock(symbol, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            order = LimitOrder(action, quantity, limit_price)
            order.outsideRth = True
            order.tif = "DAY"
            
            trade = self.ib.placeOrder(contract, order)
            await asyncio.sleep(1)

            logger.info(f"✅ Limit order placed: {action} {symbol} x {quantity} @ ${limit_price}")

            return {
                "symbol": symbol,
                "action": action,
                "quantity": quantity,
                "limit_price": limit_price,
                "order_id": trade.order.orderId,
                "status": trade.orderStatus.status
            }

        except Exception as e:
            logger.error(f"Error placing limit order for {symbol}: {e}")
            return {"error": str(e)}

    async def cancel_order(self, order_id: int) -> bool:
        """מבטל הזמנה."""
        if not self.is_connected():
            return False

        try:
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


# Instance גלובלי
ib_connector = IBConnector()