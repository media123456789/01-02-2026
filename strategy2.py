import time
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime

# parameters
SYMBOL = "BTCUSD"
TIMEFRAME = mt5.TIMEFRAME_M15
BB_PERIOD = 20
BB_DEV = 2
MAGIC_NUMBER = 123456
MAX_SPREAD = 3000  
MT5_ACCOUNT = 204198895
MT5_PASSWORD = "Ashu@1107"
MT5_SERVER = "Exness-MT5Trial7"
ADX_PERIOD = 14
ADX_THRESHOLD = 1

def check_trading_allowed():
    """Check if trading is currently allowed"""
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print("❌ Symbol info not available")
        return False
        
    if not symbol_info.trade_mode == mt5.SYMBOL_TRADE_MODE_FULL:
        print("❌ Symbol not available for trading")
        return False
        
    if symbol_info.spread > MAX_SPREAD:
        print(f"❌ Spread too high: {symbol_info.spread} points")
        return False
        
    return True

def initialize_mt5():
    """Initialize MT5 connection with full error checking"""
    try:
        if not mt5.initialize():
            print("❌ MT5 Initialization Failed")
            return False

        if not mt5.login(MT5_ACCOUNT, password=MT5_PASSWORD, server=MT5_SERVER):
            print("❌ MT5 Login Failed")
            return False

        account_info = mt5.account_info()
        if account_info is None:
            print("❌ Failed to get account info")
            return False

        symbol_info = mt5.symbol_info(SYMBOL)
        if symbol_info is None:
            print(f"❌ Symbol {SYMBOL} not found")
            return False

        if not symbol_info.visible:
            if not mt5.symbol_select(SYMBOL, True):
                print(f"❌ Failed to select {SYMBOL}")
                return False

        print("\n=== Connection Successful ===")
        print(f"✅ Connected to: {MT5_SERVER}")
        print(f"✅ Account: {account_info.login}")
        print(f"✅ Balance: {account_info.balance} USD")
        print(f"✅ Symbol: {SYMBOL}")
        print(f"✅ Spread: {symbol_info.spread} points")
        print("===========================\n")
        return True

    except Exception as e:
        print(f"❌ Initialization error: {str(e)}")
        return False

def get_candles(timeframe=TIMEFRAME, count=100):
    """Get candles with error handling"""
    try:
        if not mt5.symbol_select(SYMBOL, True):
            raise Exception(f"Symbol {SYMBOL} not accessible")

        rates = mt5.copy_rates_from_pos(SYMBOL, timeframe, 0, count)
        if rates is None or len(rates) == 0:
            raise Exception("No data received")

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        
        # Calculate Bollinger Bands
        df['sma'] = df['close'].rolling(window=BB_PERIOD).mean()
        df['std'] = df['close'].rolling(window=BB_PERIOD).std()
        df['bb_upper'] = df['sma'] + (BB_DEV * df['std'])
        df['bb_lower'] = df['sma'] - (BB_DEV * df['std'])
        
        # Calculate ADX
        high = df['high']
        low = df['low']
        close = df['close']
        
        df['plus_dm'] = high.diff()
        df['minus_dm'] = low.diff()
        
        df['plus_dm'] = df['plus_dm'].where(df['plus_dm'] > 0, 0)
        df['minus_dm'] = df['minus_dm'].where(df['minus_dm'] > 0, 0)
        
        df['tr1'] = high - low
        df['tr2'] = abs(high - close.shift())
        df['tr3'] = abs(low - close.shift())
        df['tr'] = df[['tr1', 'tr2', 'tr3']].max(axis=1)
        
        df['plus_di'] = 100 * (df['plus_dm'].rolling(window=ADX_PERIOD).mean() / df['tr'].rolling(window=ADX_PERIOD).mean())
        df['minus_di'] = 100 * (df['minus_dm'].rolling(window=ADX_PERIOD).mean() / df['tr'].rolling(window=ADX_PERIOD).mean())
        
        df['dx'] = 100 * abs(df['plus_di'] - df['minus_di']) / (df['plus_di'] + df['minus_di'])
        df['adx'] = df['dx'].rolling(window=ADX_PERIOD).mean()
        
        df['uptrend'] = df['plus_di'] > df['minus_di']
        
        current_adx = df.iloc[-1]['adx']
        current_plus_di = df.iloc[-1]['plus_di']
        current_minus_di = df.iloc[-1]['minus_di']

        print(f"\n=== ADX Analysis ===")
        print(f"Current ADX: {current_adx:.2f}")
        print(f"+DI: {current_plus_di:.2f}")
        print(f"-DI: {current_minus_di:.2f}")
        print("===================")

        if current_adx < ADX_THRESHOLD:
            print(f"❌ ADX {current_adx:.2f} below threshold {ADX_THRESHOLD} - weak trend")
            return None
        
        return df

    except Exception as e:
        print(f"❌ Error getting candles: {str(e)}")
        return None

def calculate_position_size(entry_price, signal_type, candle_size):
    """Calculate position size and stop loss based on candle size"""
    try:
        # Required inputs
        contract_size = 1.0   # 1 BTC per lot
        max_lot_size = 2.0    # Maximum allowed lot size

        # Prevent divide-by-zero
        if candle_size == 0:
            print("❌ Candle size is zero, skipping trade.")
            return 0, 0, 0, 0, False

        # Dynamically calculate quantity (rounded to 2 decimal places)
        quantity = round(100 / candle_size, 2)

        # Derive lot size (rounded to 4 decimals)
        lot_size = round(quantity / contract_size, 4)

        # Cap the lot size to the max allowed
        lot_size = min(lot_size, max_lot_size)

        # Recalculate adjusted quantity after capping (rounded to 2 decimals)
        adjusted_quantity = round(lot_size * contract_size, 2)

        # Final trade decision
        if adjusted_quantity > 500:
            print(f"❌ Skipping trade: adjusted quantity {adjusted_quantity:.2f} exceeds 500 units.")
            return 0, 0, 0, 0, False

        # Calculate dynamic stop loss and target price based on candle size
        if signal_type['type'] == 'buy':
            stop_loss = round(entry_price - candle_size, 2)
            target_price = round(entry_price + 3 * candle_size, 2)  # 1:3 risk-reward ratio
        else:  # sell
            stop_loss = round(entry_price + candle_size, 2)
            target_price = round(entry_price - 3 * candle_size, 2)  # 1:3 risk-reward ratio

        return lot_size, adjusted_quantity, contract_size, target_price, True

    except Exception as e:
        print(f"❌ Position sizing error: {str(e)}")
        return 0, 0, 0, 0, False

def is_bullish_hammer(candle):
    body = candle['close'] - candle['open']
    lower_wick = candle['open'] - candle['low']
    upper_wick = candle['high'] - candle['close']
    candle_size = candle['high'] - candle['low']
    # Even more lenient hammer requirements
    if body <= 0:
        return False
    if lower_wick < 1.0 * body:  # Reduced from 1.5x to 1.0x
        return False
    if upper_wick > 0.3 * candle_size:  # Increased from 20% to 30%
        return False
    if body < 0.3 * candle_size:  # Reduced from 30% to 20%
        return False
    return True

def is_bearish_inverted_hammer(candle):
    body = candle['open'] - candle['close']
    upper_wick = candle['high'] - candle['open']
    lower_wick = candle['close'] - candle['low']
    candle_size = candle['high'] - candle['low']
    # Even more lenient inverted hammer requirements
    if body <= 0:
        return False
    if upper_wick < 1.0 * body:  # Reduced from 1.5x to 1.0x
        return False
    if lower_wick > 0.3 * candle_size:  # Increased from 20% to 30%
        return False
    if body < 0.3 * candle_size:  # Reduced from 30% to 20%
        return False
    return True

def check_buy_signal(df):
    if len(df) < 2:
        return None
    setup = df.iloc[-2]
    breaker = df.iloc[-1]
    
    print("\n=== Buy Signal Analysis ===")
    print(f"Setup Candle:")
    print(f"  Time: {setup['time']}")
    print(f"  Open: {setup['open']:.5f}")
    print(f"  High: {setup['high']:.5f}")
    print(f"  Low: {setup['low']:.5f}")
    print(f"  Close: {setup['close']:.5f}")
    print(f"  Lower BB: {setup['bb_lower']:.5f}")
    print(f"  Upper BB: {setup['bb_upper']:.5f}")
    
    # Strict BB Check: must touch or break lower BB
    if pd.isna(setup['bb_lower']) or setup['low'] > setup['bb_lower']:
        print(f"❌ Setup candle low ({setup['low']:.5f}) not touching/breaking Lower BB ({setup['bb_lower']:.5f})")
        return None
    print(f"✅ Setup candle low ({setup['low']:.5f}) touching/breaking Lower BB ({setup['bb_lower']:.5f})")

    # Hammer Check
    is_hammer = is_bullish_hammer(setup)
    print(f"Hammer Pattern Analysis:")
    print(f"  Body: {setup['close'] - setup['open']:.5f}")
    print(f"  Lower Wick: {setup['open'] - setup['low']:.5f}")
    print(f"  Upper Wick: {setup['high'] - setup['close']:.5f}")
    print(f"  Is Valid Hammer: {is_hammer}")
    
    if not is_hammer:
        print("❌ Setup candle is not a valid bullish hammer")
        return None
    print("✅ Setup candle is a valid bullish hammer")

    # Breakout Logic
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print("❌ Failed to get symbol info")
        return None
    point = symbol_info.point
    breakout_level = setup['high'] + (10 * point)
    print(f"\nBreakout Analysis:")
    print(f"  Breakout Level: {breakout_level:.5f}")
    
    # Get current price
    tick = mt5.symbol_info_tick(SYMBOL)
    if tick is None:
        print("❌ Failed to get current price")
        return None
    
    print("\nBreaker Candle Analysis:")
    print(f"  Time: {breaker['time']}")
    print(f"  Open: {breaker['open']:.5f}")
    print(f"  High: {breaker['high']:.5f}")
    print(f"  Low: {breaker['low']:.5f}")
    print(f"  Close: {breaker['close']:.5f}")
    
    if breaker['high'] > breakout_level:
        entry_price = tick.ask
        sl_price = setup['low']
        print(f"\n✅ Breakout detected on Breaker!")
        print(f"  Current Ask Price: {entry_price:.5f}")
        print(f"  Stop Loss: {sl_price:.5f}")
        print(f"  Risk: {abs(entry_price - sl_price):.5f}")

        lot_size, adjusted_quantity, contract_size, tp_price, success = calculate_position_size(entry_price, {'type': 'buy', 'sl': sl_price}, setup['high']-setup['low'])
        print(f"\nPosition Sizing:")
        print(f"  Lot Size: {lot_size}")
        print(f"  Adjusted Quantity: {adjusted_quantity}")
        print(f"  Take Profit: {tp_price:.5f}")

        if not success or lot_size == 0:
            print("❌ Position sizing failed or invalid lot size")
            return None
        print(f"\n✅ Buy signal confirmed!")
        print(f"  Entry: {entry_price:.5f}")
        print(f"  SL: {sl_price:.5f}")
        print(f"  TP: {tp_price:.5f}")
        print(f"  Risk:Reward = 1:3")
        return {
            'type': 'buy',
            'entry': entry_price,
            'sl': sl_price,
            'tp': tp_price,
            'candle_size': setup['high']-setup['low']
        }
    else:
        print(f"❌ Breaker did not break above {breakout_level:.5f}")
    print("\n❌ No valid breakout detected in breaker candle")
    return None

def check_sell_signal(df):
    if len(df) < 2:
        return None
    setup = df.iloc[-2]
    breaker = df.iloc[-1]
    
    print("\n=== Sell Signal Analysis ===")
    print(f"Setup Candle:")
    print(f"  Time: {setup['time']}")
    print(f"  Open: {setup['open']:.5f}")
    print(f"  High: {setup['high']:.5f}")
    print(f"  Low: {setup['low']:.5f}")
    print(f"  Close: {setup['close']:.5f}")
    print(f"  Lower BB: {setup['bb_lower']:.5f}")
    print(f"  Upper BB: {setup['bb_upper']:.5f}")
    
    # Strict BB Check: must touch or break upper BB
    if pd.isna(setup['bb_upper']) or setup['high'] < setup['bb_upper']:
        print(f"❌ Setup candle high ({setup['high']:.5f}) not touching/breaking Upper BB ({setup['bb_upper']:.5f})")
        return None
    print(f"✅ Setup candle high ({setup['high']:.5f}) touching/breaking Upper BB ({setup['bb_upper']:.5f})")

    # Inverted Hammer Check
    is_inverted_hammer = is_bearish_inverted_hammer(setup)
    print(f"Inverted Hammer Pattern Analysis:")
    print(f"  Body: {setup['open'] - setup['close']:.5f}")
    print(f"  Upper Wick: {setup['high'] - setup['open']:.5f}")
    print(f"  Lower Wick: {setup['close'] - setup['low']:.5f}")
    print(f"  Is Valid Inverted Hammer: {is_inverted_hammer}")
    
    if not is_inverted_hammer:
        print("❌ Setup candle is not a valid bearish inverted hammer")
        return None
    print("✅ Setup candle is a valid bearish inverted hammer")

    # Breakout Logic
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print("❌ Failed to get symbol info")
        return None
    point = symbol_info.point
    breakout_level = setup['low'] - (10 * point)
    print(f"\nBreakout Analysis:")
    print(f"  Breakout Level: {breakout_level:.5f}")
    
    # Get current price
    tick = mt5.symbol_info_tick(SYMBOL)
    if tick is None:
        print("❌ Failed to get current price")
        return None
    
    print("\nBreaker Candle Analysis:")
    print(f"  Time: {breaker['time']}")
    print(f"  Open: {breaker['open']:.5f}")
    print(f"  High: {breaker['high']:.5f}")
    print(f"  Low: {breaker['low']:.5f}")
    print(f"  Close: {breaker['close']:.5f}")
    
    if breaker['low'] < breakout_level:
        entry_price = tick.bid
        sl_price = setup['high']
        print(f"\n✅ Breakout detected on Breaker!")
        print(f"  Current Bid Price: {entry_price:.5f}")
        print(f"  Stop Loss: {sl_price:.5f}")
        print(f"  Risk: {abs(entry_price - sl_price):.5f}")

        lot_size, adjusted_quantity, contract_size, tp_price, success = calculate_position_size(entry_price, {'type': 'sell', 'sl': sl_price}, setup['high']-setup['low'])
        print(f"\nPosition Sizing:")
        print(f"  Lot Size: {lot_size}")
        print(f"  Adjusted Quantity: {adjusted_quantity}")
        print(f"  Take Profit: {tp_price:.5f}")

        if not success or lot_size == 0:
            print("❌ Position sizing failed or invalid lot size")
            return None
        print(f"\n✅ Sell signal confirmed!")
        print(f"  Entry: {entry_price:.5f}")
        print(f"  SL: {sl_price:.5f}")
        print(f"  TP: {tp_price:.5f}")
        print(f"  Risk:Reward = 1:3")
        return {
            'type': 'sell',
            'entry': entry_price,
            'sl': sl_price,
            'tp': tp_price,
            'candle_size': setup['high']-setup['low']
        }
    else:
        print(f"❌ Breaker did not break below {breakout_level:.5f}")
    print("\n❌ No valid breakout detected in breaker candle")
    return None

def check_trailing_stop(position, entry_price, current_price, signal_type):
    """Check and update trailing stop loss"""
    try:
        # Calculate the risk (distance from entry to initial stop loss)
        risk = abs(entry_price - position.sl)
        
        # Calculate the profit target for 1:1 (where we'll start trailing)
        if signal_type == 'buy':
            profit_target = entry_price + risk
            # If price has moved in our favor by 1:1
            if current_price >= profit_target:
                # Move stop loss to entry price (break even)
                if position.sl < entry_price:
                    return entry_price
        else:  # sell
            profit_target = entry_price - risk
            # If price has moved in our favor by 1:1
            if current_price <= profit_target:
                # Move stop loss to entry price (break even)
                if position.sl > entry_price:
                    return entry_price
        
        return None  # No trailing stop update needed
        
    except Exception as e:
        print(f"❌ Error checking trailing stop: {str(e)}")
        return None

def place_trade(signal):
    """Place trade with error handling"""
    try:
        print("\n=== Trade Execution ===")
        print(f"Signal Type: {signal['type']}")
        print(f"Entry Price: {signal['entry']}")
        print(f"Stop Loss: {signal['sl']}")
        
        # Get symbol info and validate
        symbol_info = mt5.symbol_info(SYMBOL)
        if symbol_info is None:
            print("❌ Failed to get symbol info")
            return False

        if not symbol_info.visible:
            if not mt5.symbol_select(SYMBOL, True):
                print(f"❌ Failed to select {SYMBOL}")
                return False
        
        point = symbol_info.point
        tick = mt5.symbol_info_tick(SYMBOL)
        
        if tick is None:
            print("❌ Failed to get current price")
            return False

        # Get current market prices
        current_ask = tick.ask
        current_bid = tick.bid
        print(f"Current Market Prices:")
        print(f"  Ask: {current_ask:.5f}")
        print(f"  Bid: {current_bid:.5f}")
            
        lot_size, adjusted_quantity, contract_size, tp_price, success = calculate_position_size(signal['entry'], signal, signal['candle_size'])
        if not success or lot_size == 0:
            print("❌ Position sizing failed or invalid lot size")
            return False

        # Validate order parameters
        if lot_size < symbol_info.volume_min:
            print(f"❌ Lot size {lot_size} below minimum {symbol_info.volume_min}")
            return False
        if lot_size > symbol_info.volume_max:
            print(f"❌ Lot size {lot_size} above maximum {symbol_info.volume_max}")
            return False

        # Calculate stop loss in points
        if signal['type'] == 'buy':
            sl_points = int((current_ask - signal['sl']) / point)
            price = current_ask
        else:
            sl_points = int((signal['sl'] - current_bid) / point)
            price = current_bid

        print(f"\nOrder Parameters:")
        print(f"  Lot Size: {lot_size}")
        print(f"  Entry Price: {price:.5f}")
        print(f"  Stop Loss: {signal['sl']:.5f}")
        print(f"  Take Profit: {tp_price:.5f}")
        print(f"  SL Distance: {sl_points} points")

        # Prepare order request with FOK execution
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": SYMBOL,
            "volume": float(lot_size),
            "type": mt5.ORDER_TYPE_BUY if signal['type'] == 'buy' else mt5.ORDER_TYPE_SELL,
            "price": float(price),
            "sl": float(signal['sl']),
            "tp": float(tp_price),
            "deviation": 20,  # Increased deviation for better fill
            "magic": MAGIC_NUMBER,
            "comment": "python script",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_FOK,  # Fill or Kill
        }
        
        # Validate request parameters
        check_result = mt5.order_check(request)
        if check_result is None:
            print("❌ Order check failed - returned None")
            return False
            
        print(f"\nOrder Check Result:")
        print(f"  Comment: {check_result.comment}")
        print(f"  Retcode: {check_result.retcode}")
        
        # Only proceed if order check is successful
        if check_result.retcode != 0:
            print(f"❌ Order check failed with retcode: {check_result.retcode}")
            return False

        print("\nSending FOK order request...")
        result = mt5.order_send(request)
        
        if result is None:
            print("❌ Order send returned None - possible connection issue")
            return False

        print(f"\nOrder Result:")
        print(f"  Retcode: {result.retcode}")
        print(f"  Comment: {result.comment}")
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"❌ Order failed: {result.comment}")
            return False
            
        print(f"\n✅ Order executed successfully!")
        print(f"  Lot Size: {lot_size}")
        print(f"  Entry Price: {price:.5f}")
        print(f"  Stop Loss: {signal['sl']:.5f}")
        print(f"  Take Profit: {tp_price:.5f}")
        
        # Start monitoring for trailing stop
        position = mt5.positions_get(symbol=SYMBOL)[-1]  # Get the latest position
        while True:
            try:
                # Get current price
                tick = mt5.symbol_info_tick(SYMBOL)
                if tick is None:
                    break
                
                current_price = tick.bid if signal['type'] == 'buy' else tick.ask
                
                # Check if we need to update trailing stop
                new_sl = check_trailing_stop(position, price, current_price, signal['type'])
                if new_sl is not None:
                    # Modify the position with new stop loss
                    modify_request = {
                        "action": mt5.TRADE_ACTION_SLTP,
                        "symbol": SYMBOL,
                        "position": position.ticket,
                        "sl": float(new_sl),
                        "tp": float(tp_price)
                    }
                    result = mt5.order_send(modify_request)
                    if result.retcode == mt5.TRADE_RETCODE_DONE:
                        print(f"✅ Trailing stop updated to: {new_sl}")
                        position = mt5.positions_get(symbol=SYMBOL)[-1]  # Update position info
                
                # Check if position is still open
                if not mt5.positions_get(symbol=SYMBOL):
                    print("✅ Position closed")
                    break
                    
                time.sleep(1)  # Check every second
                
            except Exception as e:
                print(f"❌ Error in trailing stop monitoring: {str(e)}")
                break
        
        return True

    except Exception as e:
        print(f"❌ Error placing trade: {str(e)}")
        return False

def run_bot():
    """Main bot loop with error handling"""
    print("\n🤖 Starting Bollinger Bands Breakout Bot...")
    
    if not initialize_mt5():
        print("🛑 Bot startup failed")
        return

    failed_attempts = 0
    used_setup_candles = set()  # Track candles that have been used in setups
    
    while True:
        try:
            print("\n🔄 Checking market conditions...")
            
            # Check if trading is allowed
            if not check_trading_allowed():
                print("⚠️ Trading conditions not met. Waiting...")
                time.sleep(300)  # 5 minutes wait
                continue

            # Get latest candles
            df = get_candles()
            if df is None:
                failed_attempts += 1
                if failed_attempts >= 3:
                    print("❌ Multiple failures getting data. Restarting bot...")
                    if not initialize_mt5():
                        print("🛑 Reinitialization failed. Stopping bot.")
                        break
                    failed_attempts = 0
                time.sleep(60)  # 1 minute wait
                continue

            failed_attempts = 0  # Reset counter on successful data fetch

            # On each new candle:
            if is_setup_candle(df.iloc[-2]):  # Previous candle is setup
                if is_breaker_candle(df.iloc[-1], setup=df.iloc[-2]):
                    # Place trade immediately
                    signal = check_buy_signal(df)
                    if signal:
                        result = place_trade(signal)
                        if result:
                            time.sleep(300)
                            continue

            sell_signal = check_sell_signal(df)
            if sell_signal:
                result = place_trade(sell_signal)
                if result:
                    time.sleep(300)
                continue

            print("📉 No trade signals this cycle.")
            time.sleep(10)  

        except KeyboardInterrupt:
            print("\n🛑 Bot stopped by user")
            break
        except Exception as e:
            print(f"❌ Unexpected error: {str(e)}")
            failed_attempts += 1
            if failed_attempts >= 3:
                print("🛑 Too many errors. Stopping bot.")
                break
            time.sleep(60)  # 1 minute wait on error

    mt5.shutdown()
    print("👋 MT5 connection closed")

if __name__ == "__main__":
    try:
        run_bot()
    except KeyboardInterrupt:
        print("\n🛑 Bot stopped by user")
    finally:
        mt5.shutdown()
        print("👋 MT5 connection closed")
