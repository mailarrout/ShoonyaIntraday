import os
import pandas as pd
import pyotp
from datetime import datetime
from pytz import timezone
from PyQt5.QtWidgets import QMessageBox
from app_logger import logger
from api_helper import ShoonyaApiPy

# Timezone setup for IST
IST = timezone('Asia/Kolkata')

def load_clients(ui_reference, auto_load=False):
    """Load client credentials from file and initialize API connections
    auto_load: If True, this is an automatic load on startup (suppress some UI messages)
    """
    try:
        logger.log("INFO", "Starting client loading process", ui_reference)
        
        # Check if file exists
        if not os.path.exists("ClientInfo.txt"):
            msg = "ClientInfo.txt not found"
            logger.log("ERROR", msg, ui_reference)
            if not auto_load:  # Only show message box for manual loading
                QMessageBox.critical(ui_reference, "Error", msg)
            return False

        # Read the file
        df = pd.read_csv("ClientInfo.txt")
        if df.empty:
            msg = "ClientInfo.txt is empty"
            logger.log("WARNING", msg, ui_reference)
            if not auto_load:  # Only show message box for manual loading
                QMessageBox.warning(ui_reference, "Warning", msg)
            return False

        # Initialize clients list
        if not hasattr(ui_reference, 'clients'):
            ui_reference.clients = []
        
        # Clear existing clients
        ui_reference.clients = []

        success_count = 0
        for _, row in df.iterrows():
            try:
                login_time = datetime.now(IST)
                twoFA = pyotp.TOTP(row["token"]).now()

                client = ShoonyaApiPy()  # Create new client instance
                ret = client.login(
                    userid=row["Client ID"],
                    password=row["Password"],
                    twoFA=twoFA,
                    vendor_code=row["vc"],
                    api_secret=row["app_key"],
                    imei=row["imei"]
                )

                if ret and ret.get('stat') == 'Ok':
                    client_name = row.get("Client Name", row["Client ID"])
                    ui_reference.clients.append((client_name, row["Client ID"], client))
                    success_count += 1
                    logger.log("INFO", f"{client_name} logged in successfully at {login_time.strftime('%H:%M:%S IST')}", ui_reference)
                else:
                    error_msg = ret.get('emsg', 'Unknown error') if ret else 'No response'
                    logger.log("ERROR", f"Failed {row['Client ID']} at {login_time.strftime('%H:%M:%S IST')}: {error_msg}", ui_reference)
                    
            except Exception as e:
                logger.log("ERROR", f"Error processing client {row['Client ID']}: {str(e)}", ui_reference)
        
        # Show result based on auto_load flag
        if success_count > 0:
            msg = f"Successfully loaded {success_count} client(s)"
            logger.log("INFO", msg, ui_reference)
            if not auto_load:  # Only show message box for manual loading
                QMessageBox.information(ui_reference, "Success", msg)
            return True
        else:
            msg = "No clients were successfully loaded"
            logger.log("ERROR", msg, ui_reference)
            if not auto_load:  # Only show message box for manual loading
                QMessageBox.critical(ui_reference, "Error", msg)
            return False
            
    except Exception as e:
        error_msg = f"Unexpected error in load_clients: {str(e)}"
        logger.log("ERROR", error_msg, ui_reference)
        if not auto_load:  # Only show message box for manual loading
            QMessageBox.critical(ui_reference, "Error", error_msg)
        return False