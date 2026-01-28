from flask import Flask, render_template, Response
import requests

import io
import csv

app = Flask(__name__)

def fetch_nse_data():
    # NSE requires User-Agent and other headers to look like a browser
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Accept-Language': 'en-US,en;q=0.9',
        'Accept-Encoding': 'gzip, deflate',
        'Connection': 'keep-alive'
    }
    
    session = requests.Session()
    session.headers.update(headers)
    
    try:
        # 1. Visit homepage to get cookies
        session.get("https://www.nseindia.com", timeout=10)
        
        # 2. Fetch the CSV data
        # URL provided: https://www.nseindia.com/api/equity-stockIndices?csv=true&index=NIFTY%20500&selectValFormat=crores
        url = "https://www.nseindia.com/api/equity-stockIndices?csv=true&index=NIFTY%20500&selectValFormat=crores"
        response = session.get(url, timeout=10)
        
        if response.status_code == 200:
            # The content is CSV. We can parse it with pandas or csv module.
            # Using pandas for ease of display (to_html) or manual parsing.
            # Let's decode content with utf-8-sig to handle BOM
            content = response.content.decode('utf-8-sig')
            
            # Read CSV with standard reader first to clean headers
            csv_reader = csv.reader(io.StringIO(content))
            
            # Get raw headers and clean them (remove newlines, strip spaces)
            raw_headers = next(csv_reader)
            headers = [h.replace('\n', ' ').strip() for h in raw_headers]
            
            # Parse the rest of the rows
            data = []
            for row in csv_reader:
                # Skip empty rows or rows that don't match header length
                if row and len(row) == len(headers):
                    data.append(dict(zip(headers, row)))
            
            # Sort by VOLUME (descending)
            # Find the volume column name (it might vary slightly, but contains "VOLUME")
            volume_col = next((col for col in headers if "VOLUME" in col), None)
            if volume_col:
                def get_volume(item):
                    try:
                        # Remove commas and convert to integer
                        val = item.get(volume_col, "0").replace(",", "")
                        return int(val) if val.isdigit() else 0
                    except:
                        return 0
                
                data.sort(key=get_volume, reverse=True)
            
            return data
        else:
            return {"error": f"Failed to fetch data. Status code: {response.status_code}"}
            
    except Exception as e:
        return {"error": str(e)}

@app.route('/')
def index():
    data = fetch_nse_data()
    error = None
    columns = []
    gainers = []
    losers = []
    
    if isinstance(data, dict) and "error" in data:
        error = data["error"]
    elif data:
        all_columns = list(data[0].keys()) if data else []
        # Filter unwanted columns
        exclude_keywords = ["VALUE", "52W", "30 D", "365 D", "INDICATIVE CLOSE"]
        columns = [col for col in all_columns if not any(keyword in col for keyword in exclude_keywords)]
        
        # Identify CHNG column
        chng_col = next((col for col in all_columns if "CHNG" in col and "%" not in col), None)
        
        if chng_col:
            for row in data:
                try:
                    val = float(row.get(chng_col, "0").replace(",", ""))
                    if val >= 0:
                        gainers.append(row)
                    else:
                        losers.append(row)
                except:
                    # If parsing fails, default to losers or handle appropriately. 
                    # Here we treat 0 as gainer.
                    gainers.append(row)
            
            # Filter Gainers based on % specified ranges and LTP >= HIGH
            # Ranges: 1.5-1.65, 2.5-2.65, 4.0-4.15
            pct_chng_col = next((col for col in all_columns if "%CHNG" in col), None)
            ltp_col = next((col for col in all_columns if "LTP" in col), None)
            high_col = next((col for col in all_columns if "HIGH" in col), None)
            low_col = next((col for col in all_columns if "LOW" in col), None)
            
            low_col = next((col for col in all_columns if "LOW" in col), None)
            
            if pct_chng_col:
                filtered_gainers = []
                for row in gainers:
                    try:
                        pct_val = float(row.get(pct_chng_col, "0").replace(",", ""))
                        
                        # Check percentage ranges
                        in_range = (1.5 <= pct_val <= 1.65) or \
                                   (2.5 <= pct_val <= 2.65) or \
                                   (4.0 <= pct_val <= 4.15)
                        
                        # Check LTP >= HIGH (User requested LTP > HIGH, effectively LTP >= HIGH)
                        at_high = False
                        if ltp_col and high_col:
                            ltp_val = float(row.get(ltp_col, "0").replace(",", ""))
                            high_val = float(row.get(high_col, "0").replace(",", ""))
                            if ltp_val >= high_val:
                                at_high = True
                        
                        if in_range and at_high:
                            filtered_gainers.append(row)
                    except:
                        pass
                gainers = filtered_gainers
                
                # Filter Losers based on % specified ranges and LTP <= LOW (Trading at Low)
                # Ranges: -1.5 to -1.65, -2.5 to -2.65, -4.0 to -4.15
                filtered_losers = []
                for row in losers:
                    try:
                        pct_val = float(row.get(pct_chng_col, "0").replace(",", ""))
                        
                        # Check percentage ranges
                        in_range = (-1.65 <= pct_val <= -1.5) or \
                                   (-2.65 <= pct_val <= -2.5) or \
                                   (-4.15 <= pct_val <= -4.0)
                        
                        # Check LTP <= LOW (Effectively LTP == LOW)
                        at_low = False
                        if ltp_col and low_col:
                            ltp_val = float(row.get(ltp_col, "0").replace(",", ""))
                            low_val = float(row.get(low_col, "0").replace(",", ""))
                            # Use <= to catch floating point close equality or exact match
                            if ltp_val <= low_val:
                                at_low = True
                        
                        if in_range and at_low:
                            filtered_losers.append(row)
                    except:
                        pass
                losers = filtered_losers
                
        else:
            gainers = data # Fallback if no CHNG column found
            
    return render_template('index.html', gainers=gainers, losers=losers, columns=columns, error=error)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
