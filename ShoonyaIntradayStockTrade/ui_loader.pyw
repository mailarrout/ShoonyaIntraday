import sys
from PyQt5 import QtWidgets, uic
from PyQt5.QtCore import QTimer
from app_logger import logger
from stock_loader import start_scheduled_loading, get_stock_name
from client_loader import load_clients
from chart_loader import ChartLoader
from position_loader import PositionLoader  # Import the position loader
from api_helper import ShoonyaApiPy  # Import your API class

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        uic.loadUi("IntradayDashboard.ui", self)
        
        # Initialize logger
        logger.setup_log_widget(self.LogQFrame)
        logger.log("INFO", "Application started successfully")
        
        # Connect buttons
        self.LoadClientButton.clicked.connect(lambda: load_clients(self))
        self.GetStockNameButton.clicked.connect(lambda: get_stock_name(self))
        self.StartMonitoringButton.clicked.connect(lambda: logger.log("INFO", "Start Monitoring button clicked"))
        
        # Initialize clients list
        self.clients = []
        
        # Create API instance
        self.api_client = ShoonyaApiPy()
        
        # Initialize ChartLoader with API client
        self.chart_loader = ChartLoader(self.HLOCGraphView, self)
        
        # Connect stock table click event
        self.StockNameTableView.clicked.connect(lambda index: self.chart_loader.on_stock_clicked(index, self))
        
        # Connect Load Graph button
        self.LoadGraphButton.clicked.connect(self.chart_loader.on_load_graph_clicked)
        
        # Auto-load clients and then get stock names after 2 seconds
        load_clients(self, auto_load=True)
        QTimer.singleShot(2000, lambda: get_stock_name(self))
        
        # Initialize position loader after clients are loaded
        QTimer.singleShot(3000, lambda: setattr(self, 'position_loader', PositionLoader(self, self)))
        
        start_scheduled_loading(self)
        
        logger.log("INFO", "UI initialized successfully")

if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
