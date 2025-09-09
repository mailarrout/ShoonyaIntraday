from app_logger import logger
import mplfinance as mpf
import pandas as pd
from PyQt5.QtWidgets import QFileDialog, QMessageBox, QInputDialog, QVBoxLayout
from PyQt5.QtCore import Qt
from pathlib import Path
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import os
from datetime import datetime
import numpy as np
import matplotlib.dates as mdates


class ChartLoader:
    def __init__(self, graph_view, client_manager=None):
        self.graph_view = graph_view
        self.client_manager = client_manager
        logger.log("INFO", "ChartLoader initialized")
    
    def on_stock_clicked(self, index, ui_reference):
        """Handle stock click event - plot latest historical data"""
        try:
            # Get the model and data
            model = index.model()
            if not model:
                return
            
            # Get the symbol from the first column (assuming Symbol is column 0)
            symbol = model.data(model.index(index.row(), 2), Qt.DisplayRole)
            
            if not symbol:
                logger.log("WARNING", "No symbol found in clicked row")
                return
            
            logger.log("INFO", f"Stock clicked: {symbol}")
            
            # Find latest historical file
            latest_file = self.find_latest_historical_file(symbol)
            if not latest_file:
                error_msg = f"No historical data found for {symbol}"
                logger.log("ERROR", error_msg)
                QMessageBox.warning(ui_reference, "Data Not Found", error_msg)
                return
            
            logger.log("INFO", f"Loading historical data from: {latest_file}")
            
            # Load historical data
            df = self.load_historical_data(latest_file)
            if df is None or df.empty:
                error_msg = f"Failed to load data for {symbol}"
                logger.log("ERROR", error_msg)
                QMessageBox.warning(ui_reference, "Load Error", error_msg)
                return
            
            logger.log("INFO", f"Loaded {len(df)} records for {symbol}")
            
            # Get trade data for this symbol
            trade_data = self.get_trade_data(symbol)
            
            # Plot the data
            success = self.plot_candlestick_mplfinance(df, symbol, trade_data)
            
            if success:
                logger.log("INFO", f"Candlestick chart displayed for {symbol}")
            else:
                logger.log("ERROR", f"Failed to plot chart for {symbol}")
                QMessageBox.warning(ui_reference, "Chart Error", f"Failed to plot chart for {symbol}")
            
        except Exception as e:
            error_msg = f"Error processing stock click: {str(e)}"
            logger.log("ERROR", error_msg)
            QMessageBox.critical(ui_reference, "Error", error_msg)
    
    def get_trade_data(self, symbol):
        """Get trade data for a specific symbol from the client manager"""
        if not self.client_manager or not self.client_manager.clients:
            logger.log("WARNING", "No clients available to fetch trade data")
            return []
        
        try:
            # Use the first client to get trade book
            client_name, client_id, primary_client = self.client_manager.clients[0]
            
            # Get trade book
            trade_book = primary_client.get_trade_book()
            
            if trade_book and isinstance(trade_book, list):
                # Filter trades for the specific symbol
                symbol_trades = [trade for trade in trade_book if trade.get('tsym', '').startswith(symbol)]
                logger.log("INFO", f"Found {len(symbol_trades)} trades for {symbol}")
                return symbol_trades
            else:
                logger.log("WARNING", "No trade data returned from API")
                return []
                
        except Exception as e:
            logger.log("ERROR", f"Error fetching trade data: {str(e)}")
            return []
    
    def on_load_graph_clicked(self):
        """Handle Load Graph button click"""
        try:
            logger.log("INFO", "Load Graph button clicked")
            
            # Open file dialog to select CSV file
            file_path, _ = QFileDialog.getOpenFileName(
                self.graph_view,
                "Select Candlestick Data File",
                "",
                "CSV Files (*.csv);;All Files (*)"
            )
            
            if not file_path:
                logger.log("INFO", "User cancelled file selection")
                return
            
            logger.log("INFO", f"Selected file: {file_path}")
            
            # Load the CSV file
            df = pd.read_csv(file_path)
            logger.log("INFO", f"Loaded CSV with {len(df)} rows")
            
            # Validate the required columns (using ACTUAL CSV structure)
            required_columns = ['time', 'into', 'inth', 'intl', 'intc', 'intv']
            if not all(col in df.columns for col in required_columns):
                error_msg = f"Missing columns. Required: {required_columns}, Found: {list(df.columns)}"
                logger.log("ERROR", error_msg)
                QMessageBox.warning(
                    self.graph_view,
                    "Invalid File Format",
                    "The selected file does not contain the required columns: "
                    "time, into, inth, intl, intc, intv"
                )
                return
            
            # Extract symbol from filename (format: SYMBOL.csv in date folders)
            symbol = self.extract_symbol_from_filename(file_path)
            logger.log("INFO", f"Using symbol: {symbol}")
            
            # Get trade data for this symbol
            trade_data = self.get_trade_data(symbol)
            
            # Plot the data
            success = self.plot_candlestick_mplfinance(df, symbol, trade_data)
            
            if success:
                logger.log("INFO", f"Chart for {symbol} plotted successfully")
                QMessageBox.information(
                    self.graph_view,
                    "Success",
                    f"Chart for {symbol} loaded successfully!"
                )
            else:
                logger.log("ERROR", "Failed to plot chart")
                QMessageBox.warning(
                    self.graph_view,
                    "Error",
                    "Failed to plot the chart. Please check the file format."
                )
                
        except Exception as e:
            error_msg = f"Error loading graph file: {str(e)}"
            logger.log("ERROR", error_msg)
            QMessageBox.critical(
                self.graph_view,
                "Error",
                f"An error occurred while loading the file:\n{str(e)}"
            )
    
    def find_latest_historical_file(self, symbol):
        """Find the latest historical data file for the given symbol in date subfolders"""
        try:
            historical_dir = Path("HistoricalData")
            if not historical_dir.exists():
                logger.log("ERROR", f"HistoricalData directory not found")
                return None
            
            # Find all files for this symbol across all date subfolders
            symbol_files = []
            
            # Iterate through all date subfolders (e.g., "2025-09-08")
            for date_folder in historical_dir.iterdir():
                if date_folder.is_dir():
                    # Look for symbol file in this date folder (format: SYMBOL.csv)
                    file_path = date_folder / f"{symbol}.csv"
                    if file_path.exists():
                        try:
                            # Extract date from folder name (format: YYYY-MM-DD)
                            date_str = date_folder.name
                            file_date = datetime.strptime(date_str, "%Y-%m-%d")
                            symbol_files.append((file_date, file_path))
                            logger.log("DEBUG", f"Found file: {file_path} for date: {file_date}")
                        except ValueError as e:
                            logger.log("WARNING", f"Invalid date folder name: {date_folder.name} - {e}")
                            continue
            
            if not symbol_files:
                logger.log("ERROR", f"No historical files found for symbol: {symbol}")
                return None
            
            # Get the latest file (most recent date)
            latest_file = max(symbol_files, key=lambda x: x[0])[1]
            logger.log("INFO", f"Latest file for {symbol}: {latest_file}")
            return latest_file
            
        except Exception as e:
            logger.log("ERROR", f"Error finding historical file for {symbol}: {str(e)}")
            return None

    def load_historical_data(self, file_path):
        """Load historical data from CSV file"""
        try:
            df = pd.read_csv(file_path)
            logger.log("INFO", f"Loaded historical data with {len(df)} rows")
            return df
        except Exception as e:
            logger.log("ERROR", f"Error loading historical data: {str(e)}")
            return None

    def extract_symbol_from_filename(self, file_path):
        """Extract symbol from filename - for files named SYMBOL.csv in date folders"""
        try:
            path_obj = Path(file_path)
            # The symbol is just the filename without extension (e.g., "RELIANCE" from "RELIANCE.csv")
            symbol = path_obj.stem.upper()
            return symbol
            
        except Exception:
            return "UNKNOWN"

    def plot_candlestick_mplfinance(self, df, symbol, trade_data=None):
        """Plot candlestick chart using mplfinance with trade markers aligned to candles.

        This version builds buy/sell Series aligned to the same DatetimeIndex as plot_df
        and uses mpf.make_addplot(type='scatter') so mplfinance places the markers
        exactly on the candle index (no x-axis mismatch).
        """
        try:
            logger.log("INFO", "Starting to plot candlestick chart (with addplot markers)")

            # Clear existing widgets from graph view
            for widget in self.graph_view.findChildren(FigureCanvas):
                widget.deleteLater()

            # Convert time to datetime (day-first to match CSV like 08-09-2025)
            df['time'] = pd.to_datetime(df['time'], dayfirst=True, errors='coerce',
                                        format='%d-%m-%Y %H:%M:%S')
            df = df.sort_values('time')

            # Rename columns for mplfinance
            plot_df = df.rename(columns={
                "time": "Date",
                "into": "Open",
                "inth": "High",
                "intl": "Low",
                "intc": "Close",
                "intv": "Volume"
            })

            # set index
            plot_df.set_index("Date", inplace=True)

            logger.log("INFO", f"Plotting data with shape: {plot_df.shape}")

            # Prepare addplot marker series aligned to the same index
            buy_markers = pd.Series(data=np.nan, index=plot_df.index, dtype=float)
            sell_markers = pd.Series(data=np.nan, index=plot_df.index, dtype=float)

            if trade_data and len(trade_data) > 0:
                logger.log("INFO", f"Preparing {len(trade_data)} trade markers")
                for trade in trade_data:
                    try:
                        # prefer exchange time, then fltm
                        time_str = trade.get("exch_tm") or trade.get("fltm") or trade.get("norentm")
                        if not time_str or time_str == "01-01-1980 00:00:00":
                            continue

                        # parse datetime (dayfirst True)
                        trade_time = pd.to_datetime(time_str, dayfirst=True, errors='coerce',
                                                    format='%d-%m-%Y %H:%M:%S')
                        if pd.isna(trade_time):
                            # fallback: allow pandas to parse any reasonable format
                            trade_time = pd.to_datetime(time_str, dayfirst=True, errors='coerce')

                        if pd.isna(trade_time):
                            logger.log("WARNING", f"Could not parse trade time: {time_str}")
                            continue

                        # find nearest candle index (works for 1m, 5m, etc.)
                        diffs = (plot_df.index - trade_time).total_seconds()
                        if len(diffs) == 0:
                            continue
                        nearest_pos = int(np.abs(diffs).argmin())
                        candle_time = plot_df.index[nearest_pos]
                        candle = plot_df.iloc[nearest_pos]

                        candle_high = float(candle["High"])
                        candle_low = float(candle["Low"])
                        candle_range = max(candle_high - candle_low, 0.0001)
                        offset = max(candle_range * 0.02, 0.01)  # small visual gap

                        ttype = str(trade.get("trantype", "")).upper()
                        if ttype == "B":
                            # place below the candle low
                            marker_y = candle_low - offset
                            buy_markers.iloc[nearest_pos] = marker_y
                            logger.log("INFO", f"BUY trade {time_str} -> candle {candle_time} ; plotted at {marker_y:.2f}")

                        elif ttype == "S":
                            # place above the candle high
                            marker_y = candle_high + offset
                            sell_markers.iloc[nearest_pos] = marker_y
                            logger.log("INFO", f"SELL trade {time_str} -> candle {candle_time} ; plotted at {marker_y:.2f}")

                        else:
                            logger.log("DEBUG", f"Skipping unknown trade type: {ttype}")

                    except Exception as exc:
                        logger.log("ERROR", f"Failed mapping trade -> candle: {exc} | trade={trade}")
                        continue

            # Build addplots list for mplfinance
            addplots = []
            # Scatter green up arrows for buys
            if not buy_markers.isna().all():
                addplots.append(
                    mpf.make_addplot(buy_markers, type='scatter', marker='^', markersize=50, color='white', secondary_y=False)
                )
            # Scatter red down arrows for sells
            if not sell_markers.isna().all():
                addplots.append(
                    mpf.make_addplot(sell_markers, type='scatter', marker='v', markersize=50, color='white', secondary_y=False)
                )

            # Create custom style with dark background
            mc = mpf.make_marketcolors(
                up='#00ff00',  # green for up candles
                down='#ff0000',  # red for down candles
                edge='inherit',
                wick='inherit',
                volume='in',
                ohlc='i'
            )
            
            s = mpf.make_mpf_style(
                marketcolors=mc,
                facecolor='#002B36',  # Dark blue-green background
                edgecolor='#586e75',
                figcolor='#002B36',
                gridcolor='#073642',
                gridstyle='--',
                y_on_right=False
            )

            # Let mplfinance create its own figure and return it, with addplots
            fig, axes = mpf.plot(
                plot_df[['Open', 'High', 'Low', 'Close', 'Volume']],
                type="candle",
                style=s,  # Use our custom style
                title=f"{symbol}",
                ylabel="Price",
                volume=True,
                returnfig=True,
                show_nontrading=False,
                addplot=addplots,
                figsize=(12, 8)
            )
            
            # Set axis colors to white
            axes[0].tick_params(axis='x', colors='white')
            axes[0].tick_params(axis='y', colors='white')
            axes[0].yaxis.label.set_color('white')
            axes[0].title.set_color('white')
            
            # Set volume axis colors to white if volume subplot exists
            if len(axes) > 2:
                axes[2].tick_params(axis='x', colors='white')
                axes[2].tick_params(axis='y', colors='white')
                axes[2].yaxis.label.set_color('white')

            self.add_opening_range_lines(axes, plot_df)

            # Create canvas and attach to widget
            canvas = FigureCanvas(fig)
            layout = self.graph_view.layout()
            if layout:
                # remove existing widgets
                while layout.count():
                    item = layout.takeAt(0)
                    if item.widget():
                        item.widget().deleteLater()
            else:
                layout = QVBoxLayout()
                self.graph_view.setLayout(layout)
            layout.addWidget(canvas)
            canvas.draw()

            logger.log("INFO", "Chart plotted successfully (with addplot markers)")
            return True

        except Exception as e:
            error_msg = f"Error plotting with mplfinance: {str(e)}"
            logger.log("ERROR", error_msg)
            import traceback
            logger.log("ERROR", f"Traceback: {traceback.format_exc()}")
            return False

    def add_trade_markers(self, fig, axes, plot_df, trade_data):
        """Add buy/sell markers at the candle that matches trade time (exch_tm/fltm)."""
        try:
            price_axis = axes[0] if isinstance(axes, (list, np.ndarray)) else axes

            # Ensure datetime index
            if not isinstance(plot_df.index, pd.DatetimeIndex):
                plot_df.index = pd.to_datetime(plot_df.index)

            for trade in trade_data:
                try:
                    # Pick exch_tm if available, else fltm
                    trade_time_str = trade.get("exch_tm") or trade.get("fltm")
                    if not trade_time_str or trade_time_str == "01-01-1980 00:00:00":
                        continue

                    trade_time = pd.to_datetime(trade_time_str, format="%d-%m-%Y %H:%M:%S")

                    # Find nearest candle
                    diffs = (plot_df.index - trade_time).total_seconds()
                    nearest_idx = abs(diffs).argmin()
                    candle_time = plot_df.index[nearest_idx]
                    candle = plot_df.iloc[nearest_idx]

                    # Offset (small gap so arrow not touching candle)
                    candle_range = float(candle["High"]) - float(candle["Low"])
                    offset = max(candle_range * 0.02, 0.05)

                    # Convert x to mpl date
                    x_val = mdates.date2num(candle_time.to_pydatetime())

                    if trade.get("trantype") == "B":
                        # BUY → below Low
                        y_val = float(candle["Low"]) - offset
                        price_axis.scatter([x_val], [y_val], marker="^", s=80,
                                           facecolors="green", edgecolors="black",
                                           linewidths=0.7, zorder=10)
                        logger.log("INFO", f"BUY marker at {candle_time} (Low={candle['Low']})")

                    elif trade.get("trantype") == "S":
                        # SELL → above High
                        y_val = float(candle["High"]) + offset
                        price_axis.scatter([x_val], [y_val], marker="v", s=80,
                                           facecolors="red", edgecolors="black",
                                           linewidths=0.7, zorder=10)
                        logger.log("INFO", f"SELL marker at {candle_time} (High={candle['High']})")

                except Exception as e:
                    logger.log("ERROR", f"Trade marker error: {e} | Trade: {trade}")
                    continue

        except Exception as e:
            logger.log("ERROR", f"add_trade_markers failed: {e}")


    def add_opening_range_lines(self, axes, df):
        """Draw horizontal lines at 9:15 high/low across the whole session."""
        try:
            if not isinstance(df.index, pd.DatetimeIndex):
                return

            # Find the 9:15 AM candle
            candle = df[df.index.strftime("%H:%M") == "09:15"]
            if candle.empty:
                return

            high = float(candle["High"].iloc[0])
            low = float(candle["Low"].iloc[0])

            price_ax = axes[0] if isinstance(axes, (list, np.ndarray)) else axes

            # Use x-axis limits from chart itself
            xmin, xmax = price_ax.get_xlim()

            # Plot dashed horizontal lines across the chart
            price_ax.hlines(high, xmin, xmax, colors="#cc7d7d", linestyles="--", linewidth=1)
            price_ax.hlines(low, xmin, xmax, colors="#cc7d7d", linestyles="--", linewidth=1)

        except Exception as e:
            logger.log("ERROR", f"Failed to add 9:15 lines: {e}")

