import pandas as pd
from PyQt5.QtWidgets import QMessageBox, QTableView
from PyQt5.QtCore import QAbstractTableModel, Qt, QTimer
import pytz
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
from app_logger import logger
from historical_loader import fetch_historical_for_symbols, start_continuous_fetching, stop_continuous_fetching
from datetime import datetime, date

# Timezone setup for IST
IST = pytz.timezone('Asia/Kolkata')

# ---------------------
# QAbstractTableModel wrapper for Pandas DataFrame
# ---------------------
class PandasModel(QAbstractTableModel):
    def __init__(self, data: pd.DataFrame):
        super().__init__()
        self._data = data

    def rowCount(self, parent=None):
        return self._data.shape[0]

    def columnCount(self, parent=None):
        return self._data.shape[1]

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role == Qt.DisplayRole:
            return str(self._data.iloc[index.row(), index.column()])
        return None

    def headerData(self, col, orientation, role):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self._data.columns[col]
        return None

# ---------------------
# Main Stock Loader
# ---------------------
class StockLoader:
    def __init__(self):
        self.load_count = 0
        self.max_loads = 2
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_scheduled_load)
        self.driver = None
        self.is_loading = False
        self.ui_reference = None
        self.setup_driver()

    def setup_driver(self):
        try:
            chrome_options = Options()
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument("--start-maximized")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")

            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)

            logger.log("INFO", "Chrome driver setup completed successfully")
        except Exception as e:
            logger.log("ERROR", f"Driver setup failed: {str(e)}")
            raise

    # ---------------------
    # Scheduling
    # ---------------------
    def start_scheduled_loading(self, ui_reference):
        self.ui_reference = ui_reference
        self.timer.start(60000)  # every 1 minute
        logger.log("INFO", "Scheduled stock loading started", ui_reference)
        self.show_next_schedule_time()

    def show_next_schedule_time(self):
        if self.load_count == 0:
            next_time = "9:25 AM"
        elif self.load_count == 1:
            next_time = "9:30 AM"
        else:
            next_time = "No more scheduled loads today"
        logger.log("INFO", f"Next scheduled load: {next_time}", self.ui_reference)

    def check_scheduled_load(self):
        try:
            if self.is_loading:
                return

            current_time = datetime.now(IST).time()

            if (current_time.hour == 9 and current_time.minute == 25 and self.load_count == 0):
                self.is_loading = True
                self.load_count += 1
                logger.log("INFO", "Scheduled load 1 triggered - restarting browser", self.ui_reference)
                
                # Clean up old session and start fresh
                if self.driver:
                    self.driver.quit()
                self.setup_driver()  # Reinitialize driver
                self.get_stock_data(self.ui_reference, scheduled=True)
                self.is_loading = False

            elif (current_time.hour == 9 and current_time.minute == 30 and self.load_count == 1):
                self.is_loading = True
                self.load_count += 1
                logger.log("INFO", "Scheduled load 2 triggered - restarting browser", self.ui_reference)
                
                # Clean up old session and start fresh
                if self.driver:
                    self.driver.quit()
                self.setup_driver()  # Reinitialize driver
                self.get_stock_data(self.ui_reference, scheduled=True)
                self.is_loading = False

            elif self.load_count >= self.max_loads:
                self.timer.stop()
                logger.log("INFO", "Scheduled loading completed. Timer stopped.", self.ui_reference)

        except Exception as e:
            logger.log("ERROR", f"Error in scheduled load check: {str(e)}", self.ui_reference)
            self.is_loading = False

    # ---------------------
    # Login
    # ---------------------
    def login_to_chartink(self):
        try:
            self.driver.get("https://chartink.com/login")

            WebDriverWait(self.driver, 15).until(EC.presence_of_element_located((By.NAME, "email")))

            email_field = self.driver.find_element(By.NAME, "email")
            password_field = self.driver.find_element(By.NAME, "password")
            submit_button = self.driver.find_element(By.XPATH, "//button[@type='submit']")

            email_field.clear()
            email_field.send_keys("amiya000@gmail.com")
            password_field.clear()
            password_field.send_keys("@679893rmRM")
            submit_button.click()

            WebDriverWait(self.driver, 15).until(
                EC.any_of(
                    EC.url_contains("dashboard"),
                    EC.presence_of_element_located((By.CLASS_NAME, "user-profile"))
                )
            )

            logger.log("INFO", "Successfully logged into Chartink")
            return True

        except TimeoutException:
            logger.log("ERROR", "Timeout during Chartink login - may already be logged in")
            return False
        except Exception as e:
            logger.log("ERROR", f"Login failed: {str(e)}")
            return False

    # ---------------------
    # Fetch Stock Data
    # ---------------------
    def get_stock_data(self, ui_reference, scheduled=False):
        try:
            screener_url = "https://chartink.com/screener/5-min-inverted-hammer-day-sell-3"
            self.driver.get(screener_url)

            # If redirected to login
            if "login" in self.driver.current_url.lower():
                logger.log("INFO", "Login required. Attempting login.", ui_reference)
                if not self.login_to_chartink():
                    QMessageBox.critical(ui_reference, "Error", "Chartink login failed")
                    return False
                self.driver.get(screener_url)

            WebDriverWait(self.driver, 30).until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, "table.w-full tbody tr"))
            )

            table_html = self.driver.find_element(By.CSS_SELECTOR, "table.w-full").get_attribute("outerHTML")
            df = self.parse_table_html(table_html)

            if df.empty:
                QMessageBox.critical(ui_reference, "Error", "No stock data found.")
                return False

            self.populate_stock_table(ui_reference, df)

            msg = f"{'Scheduled' if scheduled else 'Manual'} load completed with {len(df)} stocks"
            logger.log("INFO", msg, ui_reference)
            if not scheduled:
                QMessageBox.information(ui_reference, "Success", msg)

            return True

        except TimeoutException:
            error_msg = "Timeout waiting for stock table. Chartink may be slow."
            logger.log("ERROR", error_msg, ui_reference)
            QMessageBox.critical(ui_reference, "Error", error_msg)
            return False
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            logger.log("ERROR", error_msg, ui_reference)
            QMessageBox.critical(ui_reference, "Error", error_msg)
            return False

    def parse_table_html(self, table_html: str) -> pd.DataFrame:
        try:
            soup = BeautifulSoup(table_html, "html.parser")
            headers = [th.get_text(strip=True) for th in soup.select("thead th")]
            rows = []
            for tr in soup.select("tbody tr"):
                row = [td.get_text(strip=True) for td in tr.find_all("td")]
                rows.append(row)
            df = pd.DataFrame(rows, columns=headers)
            return self.clean_dataframe(df)
        except Exception as e:
            logger.log("WARNING", f"BeautifulSoup parsing failed: {str(e)}. Trying pandas.read_html.")
            try:
                dfs = pd.read_html(table_html)
                if dfs:
                    return self.clean_dataframe(dfs[0])
            except Exception as e2:
                logger.log("ERROR", f"Both parsing methods failed: {str(e2)}")
            return pd.DataFrame()

    def clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.dropna(how='all').dropna(axis=1, how='all')
        df = df.reset_index(drop=True)
        df.columns = [str(col).strip() for col in df.columns]
        return df

    # ---------------------
    # Populate PyQt Table
    # ---------------------
    def populate_stock_table(self, ui_reference, df: pd.DataFrame):
        try:
            table_view = ui_reference.StockListQFrame.findChild(QTableView, "StockNameTableView")
            if not table_view:
                logger.log("ERROR", "StockNameTableView not found", ui_reference)
                QMessageBox.warning(ui_reference, "Warning", "Stock table view not found")
                return

            # Load dataframe into table
            model = PandasModel(df)
            table_view.setModel(model)
            table_view.resizeColumnsToContents()
            logger.log("INFO", f"Table populated with {len(df)} rows", ui_reference)

            # Start continuous 5-minute interval fetching
            symbols = df["Symbol"].tolist()
            logger.log("INFO", f"Starting continuous 5-minute fetching for {len(symbols)} symbols", ui_reference)
            
            start_continuous_fetching(ui_reference, symbols)

        except Exception as e:
            error_msg = f"Error populating table: {str(e)}"
            logger.log("ERROR", error_msg, ui_reference)
            QMessageBox.critical(ui_reference, "Error", error_msg)

    # ---------------------
    # Cleanup
    # ---------------------
    def cleanup(self):
        try:
            if self.driver:
                self.driver.quit()
                logger.log("INFO", "Chrome driver closed")
            if self.timer.isActive():
                self.timer.stop()
                logger.log("INFO", "Scheduler timer stopped")
            
            # Stop the historical loader timer
            stop_continuous_fetching()
                
        except Exception as e:
            logger.log("ERROR", f"Cleanup failed: {str(e)}")

# ---------------------
# Global instance & helper functions
# ---------------------
stock_loader = StockLoader()

def get_stock_name(ui_reference):
    try:
        return stock_loader.get_stock_data(ui_reference, scheduled=False)
    except Exception as e:
        logger.log("ERROR", f"Manual load failed: {str(e)}", ui_reference)
        QMessageBox.critical(ui_reference, "Error", f"Manual load failed: {str(e)}")
        return False

def start_scheduled_loading(ui_reference):
    try:
        stock_loader.start_scheduled_loading(ui_reference)
        return True
    except Exception as e:
        logger.log("ERROR", f"Failed to start scheduled loading: {str(e)}", ui_reference)
        QMessageBox.critical(ui_reference, "Error", f"Failed to start scheduled loading: {str(e)}")
        return False

def cleanup_resources():
    stock_loader.cleanup()