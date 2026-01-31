import time
import logging
from datetime import datetime
import MetaTrader5 as mt5
from strategy2 import (
    initialize_mt5,
    check_trading_allowed,
    get_candles,
    check_buy_signal,
    check_sell_signal,
    place_trade,
    SYMBOL,
    TIMEFRAME
)

# Configure logging with UTF-8 encoding
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('trading_bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

def log_trade_attempt(signal_type, entry_price, sl_price, tp_price):
    """Log trade attempt details"""
    logging.info(f"\n{'='*50}")
    logging.info(f"Trade Attempt - {datetime.now()}")
    logging.info(f"Signal Type: {signal_type}")
    logging.info(f"Entry Price: {entry_price:.5f}")
    logging.info(f"Stop Loss: {sl_price:.5f}")
    logging.info(f"Take Profit: {tp_price:.5f}")
    logging.info(f"{'='*50}\n")

def log_market_conditions(df):
    """Log current market conditions"""
    if df is not None and not df.empty:
        last_candle = df.iloc[-1]
        logging.info(f"\nMarket Conditions - {datetime.now()}")
        logging.info(f"Last Candle:")
        logging.info(f"  Time: {last_candle['time']}")
        logging.info(f"  Open: {last_candle['open']:.5f}")
        logging.info(f"  High: {last_candle['high']:.5f}")
        logging.info(f"  Low: {last_candle['low']:.5f}")
        logging.info(f"  Close: {last_candle['close']:.5f}")
        logging.info(f"  BB Upper: {last_candle['bb_upper']:.5f}")
        logging.info(f"  BB Lower: {last_candle['bb_lower']:.5f}")
        logging.info(f"  ADX: {last_candle['adx']:.2f}")

def run_bot():
    """Main bot loop with comprehensive error handling and immediate breaker logic"""
    logging.info("\n[INFO] Starting Bollinger Bands Breakout Bot...")
    
    if not initialize_mt5():
        logging.error("[ERROR] Bot startup failed")
        return

    failed_attempts = 0
    last_trade_time = None
    min_trade_interval = 300  # 5 minutes between trades
    
    while True:
        try:
            current_time = datetime.now()
            
            # Check if enough time has passed since last trade
            if last_trade_time and (current_time - last_trade_time).total_seconds() < min_trade_interval:
                time.sleep(10)
                continue

            logging.info("\n[INFO] Checking market conditions...")
            
            # Check if trading is allowed
            if not check_trading_allowed():
                logging.warning("[WARNING] Trading conditions not met. Waiting...")
                time.sleep(300)  # 5 minutes wait
                continue

            # Get latest candles
            df = get_candles()
            if df is None or len(df) < 2:
                failed_attempts += 1
                if failed_attempts >= 3:
                    logging.error("[ERROR] Multiple failures getting data. Restarting bot...")
                    if not initialize_mt5():
                        logging.error("[ERROR] Reinitialization failed. Stopping bot.")
                        break
                    failed_attempts = 0
                time.sleep(60)  # 1 minute wait
                continue

            failed_attempts = 0  
            
            log_market_conditions(df)

            window = df.iloc[-2:]
            

            buy_signal = check_buy_signal(window)
            if buy_signal:
                log_trade_attempt('BUY', buy_signal['entry'], buy_signal['sl'], buy_signal['tp'])
                result = place_trade(buy_signal)
                if result:
                    last_trade_time = current_time
                    logging.info("[SUCCESS] Buy trade executed successfully")
                    time.sleep(min_trade_interval)
                continue


            sell_signal = check_sell_signal(window)
            if sell_signal:
                log_trade_attempt('SELL', sell_signal['entry'], sell_signal['sl'], sell_signal['tp'])
                result = place_trade(sell_signal)
                if result:
                    last_trade_time = current_time
                    logging.info("[SUCCESS] Sell trade executed successfully")
                    time.sleep(min_trade_interval)
                continue

            logging.info("[INFO] No trade signals this cycle.")
            time.sleep(10)  

        except KeyboardInterrupt:
            logging.info("\n[INFO] Bot stopped by user")
            break
        except Exception as e:
            logging.error(f"[ERROR] Unexpected error: {str(e)}", exc_info=True)
            failed_attempts += 1
            if failed_attempts >= 3:
                logging.error("[ERROR] Too many errors. Stopping bot.")
                break
            time.sleep(60)  # 1 minute w

    mt5.shutdown()
    logging.info("[INFO] MT5 connection closed")

if __name__ == "__main__":
    try:
        run_bot()
    except KeyboardInterrupt:
        logging.info("\n[INFO] Bot stopped by user")
    except Exception as e:
        logging.error(f"[ERROR] Fatal error: {str(e)}", exc_info=True)
    finally:
        mt5.shutdown()
        logging.info("[INFO] MT5 connection closed")
