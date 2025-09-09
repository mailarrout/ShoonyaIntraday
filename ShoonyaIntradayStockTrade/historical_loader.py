import os
from datetime import datetime, date, time, timedelta
import pytz
import pandas as pd
from app_logger import logger
from PyQt5.QtCore import QTimer
from FiveMinInvertedHammer import run_strategy

continuous_timer = None

def load_token_map(symbol_file="NSE_symbols.txt"):
    """Load NSE symbol-token mapping from file"""
    if not os.path.exists(symbol_file):
        raise FileNotFoundError(f"Symbol file not found: {symbol_file}")

    df = pd.read_csv(symbol_file)
    token_map = {row["Symbol"].strip().upper(): str(row["Token"]) for _, row in df.iterrows()}
    logger.log("INFO", f"Loaded {len(token_map)} symbols from {symbol_file}")
    return token_map

def start_continuous_fetching(ui_reference, symbols):
    """Start the 5-minute interval timer with 30-second delay for strategy"""
    global continuous_timer
    
    # Stop existing timer if any
    stop_continuous_fetching()
    
    # Create a new timer that triggers at XX:00:30, XX:05:30, etc.
    continuous_timer = QTimer()
    
    def fetch_with_delay():
        # Fetch data first
        fetch_historical_for_symbols(ui_reference, symbols)
        # Strategy will be automatically called after data loading completes
    
    # Calculate time until next 5-minute interval with 30-second offset
    now = datetime.now()
    next_minute = (now.minute // 5 + 1) * 5
    if next_minute >= 60:
        next_minute = 0
    next_time = now.replace(minute=next_minute, second=30, microsecond=0)
    if next_time <= now:
        next_time = next_time + timedelta(minutes=5)
    
    delay_ms = (next_time - now).total_seconds() * 1000
    
    # Set up the timer
    continuous_timer.timeout.connect(fetch_with_delay)
    continuous_timer.start(300000)  # 5 minutes in milliseconds
    
    # Trigger first fetch after calculated delay
    QTimer.singleShot(int(delay_ms), fetch_with_delay)
    
    logger.log("INFO", f"Continuous 5-minute fetching started with {delay_ms/1000:.0f}s initial delay", ui_reference)

def stop_continuous_fetching():
    """Stop the continuous timer"""
    global continuous_timer
    if continuous_timer and continuous_timer.isActive():
        continuous_timer.stop()
        logger.log("INFO", "Continuous fetching stopped")

def fetch_historical_for_symbols(ui_reference, symbols, target_date=None, interval_minutes=5):
    """Fetch historical OHLC for given stock symbols using existing clients"""
    print("fetch_historical_for_symbols")
    if not hasattr(ui_reference, "clients") or not ui_reference.clients:
        logger.log("ERROR", "No logged-in clients available. Please load clients first.", ui_reference)
        return False

    # Pick the first client from client_loader
    client_name, client_id, client = ui_reference.clients[0]
    logger.log("INFO", f"Using client {client_name} ({client_id}) for historical fetch", ui_reference)

    # Default to today's date if not provided
    if target_date is None:
        target_date = date.today()

    ist = pytz.timezone("Asia/Kolkata")
    now_ist = datetime.now(ist)
    
    # Market hours
    market_open = ist.localize(datetime.combine(target_date, time(9, 15)))
    market_close = ist.localize(datetime.combine(target_date, time(15, 30)))
    
    # Set start time to market open or current time if after market close
    if now_ist > market_close:
        starttime_ist = market_open
        endtime_ist = market_close
    elif now_ist < market_open:
        # Before market opens, get previous day's data or nothing
        logger.log("INFO", "Market not open yet", ui_reference)
        return False
    else:
        # During market hours, get data from market open to current time
        starttime_ist = market_open
        endtime_ist = now_ist
    
    # Convert to UTC timestamps for the API
    starttime = int(starttime_ist.astimezone(pytz.UTC).timestamp())
    endtime = int(endtime_ist.astimezone(pytz.UTC).timestamp())

    logger.log("INFO", f"Fetching OHLC data for {len(symbols)} symbols from {starttime_ist.strftime('%H:%M')} to {endtime_ist.strftime('%H:%M')}", ui_reference)

    # Output folder with date-based subfolder
    output_dir = os.path.join(os.getcwd(), "HistoricalData", target_date.strftime('%Y-%m-%d'))
    os.makedirs(output_dir, exist_ok=True)

    # Load token mapping
    token_map = load_token_map()

    success_count = 0
    for symbol in symbols:
        sym = symbol.strip().upper()
        if sym not in token_map:
            logger.log("WARNING", f"Token not found for {sym}. Skipping.", ui_reference)
            continue

        token = token_map[sym]
        logger.log("INFO", f"📊 Fetching {sym} (token={token}) from {starttime_ist.strftime('%H:%M')} to {endtime_ist.strftime('%H:%M')}", ui_reference)

        try:
            data = client.get_time_price_series(
                exchange="NSE",
                token=token,
                starttime=starttime,
                endtime=endtime,
                interval=5
            )
            
            if data and isinstance(data, list):
                df = pd.DataFrame(data)
                if not df.empty:
                    # DON'T convert timestamp - keep the original format "dd-mm-yyyy HH:MM:SS"
                    # The API returns time in the format we need: "02-06-2020 15:46:23"
                    
                    # Save to file
                    filename = f"{sym}.csv"
                    filepath = os.path.join(output_dir, filename)
                    
                    # Always overwrite with complete data for the day
                    df.to_csv(filepath, index=False)
                    
                    success_count += 1
                    logger.log("INFO", f"✅ Saved {len(df)} candles for {sym} → {filepath}", ui_reference)
                else:
                    logger.log("WARNING", f"⚠️ No data for {sym} in this time range", ui_reference)
            else:
                logger.log("WARNING", f"⚠️ No data returned for {sym}", ui_reference)
                
        except Exception as e:
            logger.log("ERROR", f"Failed fetching {sym}: {str(e)}", ui_reference)

    if success_count > 0:
        logger.log("INFO", f"Completed historical fetch for {success_count} symbols", ui_reference)
        
        # Run the strategy after data is loaded (only during market hours)
        current_time = datetime.now(ist)
        if market_open <= current_time <= market_close:
            # Wait 2 seconds to ensure all files are written, then run strategy
            from PyQt5.QtCore import QTimer
            QTimer.singleShot(2000, lambda: run_strategy(ui_reference))
        
        return True
    else:
        logger.log("WARNING", "No historical data fetched", ui_reference)
        return False