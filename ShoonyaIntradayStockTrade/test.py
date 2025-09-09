import pandas as pd
import pyotp as otp
from api_helper import ShoonyaApiPy

# Configuration
CLIENT_INFO_FILE = "C:\\Users\\HP\\OneDrive\\Desktop\\Shoonya\\ShoonyaApi-py-master\\ClientInfo.txt"

def login_and_place_order():
    try:
        # Read client info
        df_profile = pd.read_csv(CLIENT_INFO_FILE)
        
        if len(df_profile) == 0:
            print("No client information found in the file")
            return
        
        # Take the first client from the list
        client_info = df_profile.iloc[0]
        
        # Generate TOTP
        twoFA = otp.TOTP(client_info["token"]).now()
        
        # Initialize and login
        client = ShoonyaApiPy()
        login_response = client.login(
            userid=client_info["Client ID"],
            password=client_info["Password"],
            twoFA=twoFA,
            vendor_code=client_info["vc"],
            api_secret=client_info["app_key"],
            imei=client_info["imei"],
        )
        
        if login_response and login_response.get('stat') == 'Ok':
            print(f"Login successful for {client_info['Client ID']}")
            
            # Place a test order
            order_response = client.place_order(
                buy_or_sell='B',
                product_type='I',
                exchange='NSE',
                tradingsymbol='INFY-EQ',
                quantity=1,
                discloseqty=0,
                price_type='MKT',
                price=0,
                trigger_price=0,
                retention='DAY',
                remarks='test_order_001'
            )
            
            print("Order response:", order_response)
            
            if order_response and order_response.get('stat') == 'Ok':
                print("Order placed successfully!")
                print(f"Order ID: {order_response.get('norenordno')}")
            else:
                print(f"Order failed: {order_response.get('emsg', 'Unknown error')}")


            order_result = client.place_order(buy_or_sell="S", product_type="I", exchange="NSE", tradingsymbol="SGIL-EQ", quantity=10, discloseqty=0, price_type='MKT', price=0, trigger_price=0, retention='DAY', remarks='Exit_SGIL-EQ')
            print(order_result)
        else:
            print(f"Login failed: {login_response.get('emsg', 'Unknown error')}")
            
    except Exception as e:
        print(f"Error: {str(e)}")

if __name__ == "__main__":
    login_and_place_order()