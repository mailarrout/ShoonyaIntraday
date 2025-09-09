from PyQt5.QtWidgets import QPlainTextEdit
from datetime import datetime
import os
import logging

class AppLogger:
    def __init__(self):
        self.log_widget = None
        self.file_logger = None
        self.setup_file_logger()
    
    def setup_file_logger(self):
        """Setup file logging to app folder"""
        try:
            # Create app folder if it doesn't exist
            app_folder = os.path.join(os.getcwd(), "app")
            os.makedirs(app_folder, exist_ok=True)
            
            # Create log file path with current date
            log_filename = f"app_log_{datetime.now().strftime('%Y-%m-%d')}.log"
            log_filepath = os.path.join(app_folder, log_filename)
            
            # Setup file logger
            self.file_logger = logging.getLogger('app_logger')
            self.file_logger.setLevel(logging.INFO)
            
            # Remove existing handlers to avoid duplicates
            if self.file_logger.handlers:
                self.file_logger.handlers.clear()
            
            # Create file handler
            file_handler = logging.FileHandler(log_filepath, encoding='utf-8')
            file_handler.setLevel(logging.INFO)
            
            # Create formatter
            formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            file_handler.setFormatter(formatter)
            
            # Add handler to logger
            self.file_logger.addHandler(file_handler)
            
            # Log initialization message
            self.file_logger.info("Application logger initialized successfully")
            
        except Exception as e:
            print(f"ERROR: Failed to setup file logger: {str(e)}")
    
    def setup_log_widget(self, log_frame):
        """Find the existing QPlainTextEdit in LogQFrame"""
        # Find the QPlainTextEdit in the LogQFrame
        self.log_widget = log_frame.findChild(QPlainTextEdit, "LogTextEdit")
        
        if self.log_widget:
            self.log_widget.setReadOnly(True)
        else:
            print("ERROR: LogTextEdit not found in LogQFrame")
            self.log_to_file("ERROR", "LogTextEdit not found in LogQFrame")
        
        return self.log_widget
    
    def log_to_file(self, level, message):
        """Log message to file only"""
        if self.file_logger:
            if level == "INFO":
                self.file_logger.info(message)
            elif level == "WARNING":
                self.file_logger.warning(message)
            elif level == "ERROR":
                self.file_logger.error(message)
            elif level == "DEBUG":
                self.file_logger.debug(message)
            else:
                self.file_logger.info(message)
    
    def log(self, level, message, ui_reference=None):
        """Log a message with timestamp and level to both UI and file"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        # Create plain text log entry
        log_entry = f"[{timestamp}] {level}: {message}"
        
        # Print to console
        print(log_entry)
        
        # Log to file
        self.log_to_file(level, message)
        
        # Add to UI log text edit if available
        if ui_reference and hasattr(ui_reference, 'LogQFrame'):
            if not self.log_widget:
                self.setup_log_widget(ui_reference.LogQFrame)
            
            if self.log_widget:
                # Append plain text
                self.log_widget.appendPlainText(log_entry)
        
        return log_entry

# Create a global logger instance
logger = AppLogger()