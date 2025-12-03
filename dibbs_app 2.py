import sys
import os
import threading
import webbrowser
import pandas as pd
import time
from datetime import datetime
from flask import Flask, render_template_string, request, send_file, jsonify

# --- 1. SCRAPER ENGINE (Selenium) ---
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup

def get_driver():
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    # Keep browser visible to bypass DoD anti-bot checks
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

def run_scraper(fsc, keyword, max_pages):
    driver = get_driver()
    data = []
    try:
        # Navigate and handle 'Agree' button
        driver.get("https://www.dibbs.bsm.dla.mil/Rfq/")
        try:
            WebDriverWait(driver, 3).until(EC.element_to_be_clickable((By.XPATH, "//input[@value='OK']"))).click()
        except: pass

        if "RfqRecs" not in driver.current_url:
            driver.get("https://www.dibbs.bsm.dla.mil/Rfq/RfqRecs.aspx")

        # Search
        WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.NAME, "ctl00$cph1$txtSearchValue"))).send_keys(fsc)
        driver.find_element(By.NAME, "ctl00$cph1$btnSearch").click()

        # Extract
        current_page = 1
        while current_page <= max_pages:
            WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "table")))
            soup = BeautifulSoup(driver.page_source, 'html.parser')
            
            # Find RFQ Table
            target_table = None
            for t in soup.find_all("table"):
                if "RFQ" in t.get_text() and "Nomenclature" in t.get_text():
                    target_table = t; break
            
            if target_table:
                for row in target_table.find_all("tr")[1:]:
                    cols = row.find_all("td")
                    if len(cols) > 3:
                        nom = cols[2].text.strip()
                        if keyword.lower() in nom.lower():
                            link = cols[1].find("a")
                            data.append({
                                "RFQ": link.text.strip() if link else "N/A",
                                "NSN": cols[3].text.strip().replace("-", ""),
                                "Nomenclature": nom,
                                "Qty": cols[4].text.strip(),
                                "Date": cols[5].text.strip(),
                                "Link": "https://www.dibbs.bsm.dla.mil" + link['href'] if link else ""
                            })
            
            # Pagination
            current_page += 1
            if current_page <= max_pages:
                try: driver.find_element(By.XPATH, "//a[contains(text(), 'Next')]").click()
                except: break
    except Exception as e: print(e)
    finally: driver.quit()
    return data

def get_history(nsn):
    driver = get_driver()
    history = []
    try:
        driver.get("https://www.dibbs.bsm.dla.mil/Awards/AwardsRecs.aspx")
        try: WebDriverWait(driver, 3).until(EC.element_to_be_clickable((By.XPATH, "//input[@value='OK']"))).click()
        except: pass
        
        search = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.NAME, "ctl00$cph1$txtSearchValue")))
        search.clear(); search.send_keys(nsn)
        driver.find_element(By.NAME, "ctl00$cph1$btnSearch").click()

        WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.TAG_NAME, "table")))
        soup = BeautifulSoup(driver.page_source, 'html.parser')

        for t in soup.find_all("table"):
            if "Contract" in t.get_text():
                for row in t.find_all("tr")[1:16]:
                    cols = row.find_all("td")
                    if len(cols) > 4:
                        history.append({"Vendor": cols[2].text.strip(), "Date": cols[3].text.strip(), "Price": cols[4].text.strip()})
                break
    except: pass
    finally: driver.quit()
    return history

# --- 2. WEB APP (Flask) ---
app = Flask(__name__)

# The HTML GUI is embedded right here
HTML_GUI = """
<!DOCTYPE html>
<html>
<head>
    <title>DLA Local App</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { background: #f8f9fa; padding: 20px; }
        .card { box-shadow: 0 4px 6px rgba(0,0,0,0.1); border:none; border-radius:10px; }
        .btn-primary { background: #0d6efd; }
        .overlay { position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(255,255,255,0.9); z-index:99; display:flex; justify-content:center; align-items:center; }
    </style>
</head>
<body>
    <div id="loader" class="overlay d-none">
        <div class="text-center">
            <div class="spinner-border text-primary" style="width: 3rem; height: 3rem;"></div>
            <h4 class="mt-3">Working... Check the popup browser window.</h4>
        </div>
    </div>

    <div class="container">
        <div class="row">
            <div class="col-md-4">
                <div class="card p-3 mb-3">
                    <h4>Search DIBBS</h4>
                    <input type="text" id="fsc" class="form-control mb-2" value="5310" placeholder="FSC (e.g. 5310)">
                    <input type="text" id="key" class="form-control mb-2" placeholder="Keyword (Optional)">
                    <input type="number" id="pg" class="form-control mb-3" value="1" max="10" placeholder="Pages">
                    <button onclick="runScan()" class="btn btn-primary w-100">SCAN NOW</button>
                </div>
                
                <div id="chartPanel" class="card p-3 d-none">
                    <h5>Price History: <span id="chartTitle" class="text-primary"></span></h5>
                    <canvas id="myChart"></canvas>
                </div>
            </div>

            <div class="col-md-8">
                <div class="card p-3">
                    <div class="d-flex justify-content-between mb-3">
                        <h5>Live Listings</h5>
                        <button id="dlBtn" onclick="downloadExcel()" class="btn btn-success btn-sm d-none">Download Excel</button>
                    </div>
                    <div class="table-responsive" style="max-height: 80vh; overflow:auto;">
                        <table class="table table-hover" id="resTable">
                            <thead class="table-light"><tr><th>RFQ</th><th>NSN</th><th>Item</th><th>Qty</th><th>Action</th></tr></thead>
                            <tbody><tr><td colspan="5" class="text-center">Ready to scan.</td></tr></tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    </div>

<script>
let lastData = [];
let myChart = null;

async function runScan() {
    document.getElementById('loader').classList.remove('d-none');
    const fsc = document.getElementById('fsc').value;
    const key = document.getElementById('key').value;
    const pg = document.getElementById('pg').value;

    const res = await fetch('/api/scan', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({fsc, key, pg})
    });
    const data = await res.json();
    
    lastData = data;
    renderTable(data);
    if(data.length > 0) document.getElementById('dlBtn').classList.remove('d-none');
    document.getElementById('loader').classList.add('d-none');
}

function renderTable(data) {
    const tbody = document.querySelector('#resTable tbody');
    tbody.innerHTML = '';
    if(data.length === 0) { tbody.innerHTML = '<tr><td colspan="5" class="text-center">No results found.</td></tr>'; return;}
    
    data.forEach(row => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><a href="${row.Link}" target="_blank">${row.RFQ}</a></td>
            <td>${row.NSN}</td>
            <td>${row.Nomenclature}</td>
            <td>${row.Qty}</td>
            <td><button class="btn btn-sm btn-outline-info" onclick="analyze('${row.NSN}')">Chart</button></td>
        `;
        tbody.appendChild(tr);
    });
}

async function analyze(nsn) {
    document.getElementById('loader').classList.remove('d-none');
    const res = await fetch('/api/analyze', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({nsn})
    });
    const h = await res.json();
    document.getElementById('loader').classList.add('d-none');
    
    if(h.length === 0) { alert('No history found for ' + nsn); return; }
    
    document.getElementById('chartPanel').classList.remove('d-none');
    document.getElementById('chartTitle').innerText = nsn;
    
    // Process Data
    const prices = h.map(x => parseFloat(x.Price.replace(/[$,]/g, '')));
    const dates = h.map(x => x.Date);
    
    const ctx = document.getElementById('myChart');
    if(myChart) myChart.destroy();
    myChart = new Chart(ctx, {
        type: 'line',
        data: { labels: dates, datasets: [{ label: 'Price ($)', data: prices, borderColor: '#0d6efd', tension: 0.1 }] }
    });
}

function downloadExcel() {
    if(lastData.length === 0) return;
    fetch('/api/download', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify(lastData)
    })
    .then(r => r.blob())
    .then(blob => {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a'); a.href = url; a.download = "dibbs_export.xlsx"; 
        document.body.appendChild(a); a.click(); a.remove();
    });
}
</script>
</body>
</html>
"""

@app.route('/')
def index(): return render_template_string(HTML_GUI)

@app.route('/api/scan', methods=['POST'])
def api_scan():
    d = request.json
    return jsonify(run_scraper(d['fsc'], d['key'], int(d['pg'])))

@app.route('/api/analyze', methods=['POST'])
def api_analyze():
    return jsonify(get_history(request.json['nsn']))

@app.route('/api/download', methods=['POST'])
def api_dl():
    df = pd.DataFrame(request.json)
    path = os.path.join(os.getcwd(), "temp_export.xlsx")
    df.to_excel(path, index=False)
    return send_file(path, as_attachment=True, download_name="dibbs_results.xlsx")

if __name__ == '__main__':
    url = "http://127.0.0.1:5000"
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app.run(port=5000)
