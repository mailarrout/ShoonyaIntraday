import os
import pandas as pd
from datetime import datetime, time
import pytz
from app_logger import logger

# Timezone setup for IST
IST = pytz.timezone('Asia/Kolkata')

def load_historical_data(date_folder, ui_reference=None):
    """Load all historical data files from the specified date folder"""
    data_dict = {}
    folder_path = os.path.join("HistoricalData", date_folder)
    
    if not os.path.exists(folder_path):
        msg = f"Folder not found: {folder_path}"
        if ui_reference:
            logger.log("WARNING", msg, ui_reference)
        else:
            print(msg)
        return data_dict
    
    for filename in os.listdir(folder_path):
        if filename.endswith(".csv"):
            symbol = filename.replace(".csv", "")
            filepath = os.path.join(folder_path, filename)
            try:
                df = pd.read_csv(filepath)

                # 🔹 Normalize column names
                df.columns = [col.strip().lower() for col in df.columns]

                # 🔹 Map your custom names to standard OHLCV
                column_mapping = {
                    "into": "open",
                    "inth": "high",
                    "intl": "low",
                    "intc": "close",
                    "intv": "volume",
                    "time": "time"
                }
                df = df.rename(columns=column_mapping)

                # 🔹 Ensure required columns exist
                required_cols = {"time", "open", "high", "low", "close", "volume"}
                missing = required_cols - set(df.columns)
                if missing:
                    msg = f"{filename} missing columns: {missing}"
                    if ui_reference:
                        logger.log("ERROR", msg, ui_reference)
                    else:
                        print(msg)
                    continue

                # 🔹 Convert time column
                df['time'] = pd.to_datetime(df['time'], format='%d-%m-%Y %H:%M:%S', errors='coerce')
                df = df.dropna(subset=['time'])
                df = df.sort_values('time')

                data_dict[symbol] = df
                if ui_reference:
                    logger.log("DEBUG", f"Loaded data for {symbol}: {len(df)} rows", ui_reference)
            except Exception as e:
                error_msg = f"Error loading {filename}: {str(e)}"
                if ui_reference:
                    logger.log("ERROR", error_msg, ui_reference)
                else:
                    print(error_msg)
    
    return data_dict


def calculate_915_low(data_dict, ui_reference=None):
    """Calculate the 9:15 AM low for each symbol"""
    nine_fifteen_lows = {}
    
    for symbol, df in data_dict.items():
        # Filter for 9:15 AM candle
        nine_fifteen_candle = df[df['time'].dt.time == time(9, 15)]
        if not nine_fifteen_candle.empty:
            nine_fifteen_lows[symbol] = nine_fifteen_candle['low'].iloc[0]
        else:
            # If no 9:15 candle, use the first available candle before 9:20
            early_candles = df[df['time'].dt.time < time(9, 20)]
            if not early_candles.empty:
                nine_fifteen_lows[symbol] = early_candles['low'].iloc[0]
            else:
                nine_fifteen_lows[symbol] = None
                if ui_reference:
                    logger.log("WARNING", f"No 9:15 low found for {symbol}", ui_reference)
    
    return nine_fifteen_lows

def find_reference_candle(df, current_time, ui_reference=None):
    """Find a high volume candle that acts as reference candle"""
    # Get candles up to the current time
    df_up_to_now = df[df['time'] <= current_time]
    
    if len(df_up_to_now) < 2:
        return None
    
    # Find candles with volume higher than previous candle
    df_up_to_now = df_up_to_now.copy()
    df_up_to_now['prev_volume'] = df_up_to_now['volume'].shift(1)
    high_volume_candles = df_up_to_now[df_up_to_now['volume'] > df_up_to_now['prev_volume']]
    
    if high_volume_candles.empty:
        return None
    
    # Return the most recent high volume candle
    return high_volume_candles.iloc[-1]

def check_sell_condition(df, reference_candle, current_time, nine_fifteen_low, ui_reference=None):
    """Check if sell condition is met"""
    # Skip if nine_fifteen_low is None
    if nine_fifteen_low is None:
        return False
    
    # Get candles after reference candle up to current time
    ref_time = reference_candle['time']
    subsequent_candles = df[(df['time'] > ref_time) & (df['time'] <= current_time)]
    
    if len(subsequent_candles) < 3 or len(subsequent_candles) > 4:
        return False
    
    # Check if any candle has high volume and closes below reference candle low
    for _, candle in subsequent_candles.iterrows():
        if candle['volume'] > subsequent_candles['volume'].shift(1).iloc[0] and candle['close'] < reference_candle['low']:
            # Additional check: candle should be forming below 9:15 low
            if candle['low'] < nine_fifteen_low:
                return True
    
    return False

def run_strategy(ui_reference=None):
    """Main strategy execution function - paper trading only (prints signals)"""
    try:
        # Get current date in IST
        current_time_ist = datetime.now(IST)
        date_folder = current_time_ist.strftime('%Y-%m-%d')
        
        # Log start of strategy
        if ui_reference:
            logger.log("INFO", f"Running 5MinInvertedHammer strategy at {current_time_ist.strftime('%H:%M:%S')} IST", ui_reference)
        else:
            print(f"Running 5MinInvertedHammer strategy at {current_time_ist.strftime('%H:%M:%S')} IST")
        
        # Load historical data
        data_dict = load_historical_data(date_folder, ui_reference)
        
        if not data_dict:
            msg = "No historical data found for strategy"
            if ui_reference:
                logger.log("WARNING", msg, ui_reference)
            else:
                print(msg)
            return
        
        # Calculate 9:15 AM lows
        nine_fifteen_lows = calculate_915_low(data_dict, ui_reference)
        
        # Check each symbol for trading opportunities
        signals_found = 0
        for symbol, df in data_dict.items():
            if symbol not in nine_fifteen_lows or nine_fifteen_lows[symbol] is None:
                continue
            
            # Find reference candle
            reference_candle = find_reference_candle(df, current_time_ist, ui_reference)
            
            if reference_candle is None:
                continue
            
            # Check sell condition
            if check_sell_condition(df, reference_candle, current_time_ist, nine_fifteen_lows[symbol], ui_reference):
                # Sell condition met - paper trade only (print statement)
                sl_price = reference_candle['high']  # SL is reference candle high
                current_price = df[df['time'] <= current_time_ist].iloc[-1]['close']
                
                msg = (f"PAPER TRADE - SELL SIGNAL for {symbol} at {current_time_ist.strftime('%H:%M:%S')} IST. "
                      f"Price: {current_price}, SL: {sl_price}. "
                      f"Reference candle: Time={reference_candle['time'].strftime('%H:%M')}, "
                      f"High={reference_candle['high']}, Low={reference_candle['low']}, "
                      f"Volume={reference_candle['volume']}")
                
                if ui_reference:
                    logger.log("TRADE", msg, ui_reference)
                else:
                    print(msg)
                
                signals_found += 1
        
        if signals_found == 0 and ui_reference:
            logger.log("INFO", "No trade signals found in this cycle", ui_reference)
    
    except Exception as e:
        error_msg = f"Error in 5MinInvertedHammer strategy: {str(e)}"
        if ui_reference:
            logger.log("ERROR", error_msg, ui_reference)
        else:
            print(error_msg)