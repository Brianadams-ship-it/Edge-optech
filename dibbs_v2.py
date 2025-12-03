import sys
import os
import threading
import webbrowser
import json
import time
from datetime import datetime
from flask import Flask, render_template_string, request, jsonify

# --- SCRAPING ENGINE (Updated with 'AI' Heuristics) ---
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup

# --- DATA STORAGE (The 'SaaS' Foundation) ---
DB_FILE = "edge_optech_db.json"

def load_db():
    if not os.path.exists(DB_FILE): return {"watchlist": []}
    with open(DB_FILE, 'r') as f: return json.load(f)

def save_db(data):
    with open(DB_FILE, 'w') as f: json.dump(data, f, indent=4)

def get_driver():
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

def run_scraper(fsc, keyword, max_pages):
    driver = get_driver()
    data = []
    try:
        driver.get("https://www.dibbs.bsm.dla.mil/Rfq/")
        try: WebDriverWait(driver, 3).until(EC.element_to_be_clickable((By.XPATH, "//input[@value='OK']"))).click()
        except: pass

        if "RfqRecs" not in driver.current_url:
            driver.get("https://www.dibbs.bsm.dla.mil/Rfq/RfqRecs.aspx")

        WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.NAME, "ctl00$cph1$txtSearchValue"))).send_keys(fsc)
        driver.find_element(By.NAME, "ctl00$cph1$btnSearch").click()

        current_page = 1
        while current_page <= max_pages:
            WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "table")))
            soup = BeautifulSoup(driver.page_source, 'html.parser')
            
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
                            link_elem = cols[1].find("a")
                            rfq_id = link_elem.text.strip() if link_elem else "N/A"
                            nsn = cols[3].text.strip().replace("-", "")
                            qty = cols[4].text.strip()
                            date = cols[5].text.strip()
                            
                            # --- THE "AI" SCORING ENGINE ---
                            ai_tag = "Standard"
                            score = 1
                            
                            # Rule 1: Micro-Manufacturing (Simple Hardware, High Qty)
                            if any(x in nom.lower() for x in ['washer', 'spacer', 'pin', 'screw', 'plate', 'bracket']) and int(qty) > 50:
                                ai_tag = "🔥 Micro-Mfg"
                                score = 3
                            
                            # Rule 2: Obsolescence / High Value (Complex items, Low Qty)
                            elif int(qty) < 5 and any(x in nom.lower() for x in ['assembly', 'circuit', 'valve', 'controller']):
                                ai_tag = "💎 Obsolescence"
                                score = 2

                            data.append({
                                "RFQ": rfq_id,
                                "NSN": nsn,
                                "Nomenclature": nom,
                                "Qty": qty,
                                "Date": date,
                                "Link": "https://www.dibbs.bsm.dla.mil" + link_elem['href'] if link_elem else "",
                                "Tag": ai_tag,
                                "Score": score
                            })
            
            current_page += 1
            if current_page <= max_pages:
                try: driver.find_element(By.XPATH, "//a[contains(text(), 'Next')]").click()
                except: break
    except Exception as e: print(e)
    finally: driver.quit()
    return sorted(data, key=lambda x: x['Score'], reverse=True) # Sort by best opportunity

# --- FLASK BACKEND ---
app = Flask(__name__)

HTML_GUI = """
<!DOCTYPE html>
<html>
<head>
    <title>Edge Op-Tech v2.0</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.7.2/font/bootstrap-icons.css">
    <style>
        body { background: #1a1d20; color: #e9ecef; font-family: 'Segoe UI', sans-serif; }
        .card { background: #212529; border: 1px solid #343a40; box-shadow: 0 4px 10px rgba(0,0,0,0.3); }
        .text-accent { color: #0dcaf0; }
        .btn-primary { background: #0d6efd; border: none; }
        .tag-micro { background: #198754; color: white; padding: 2px 8px; border-radius: 4px; font-size: 0.8em; }
        .tag-obs { background: #ffc107; color: black; padding: 2px 8px; border-radius: 4px; font-size: 0.8em; }
        .table { color: #dee2e6; }
        .table-hover tbody tr:hover { background-color: #2c3034; }
        .overlay { position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.8); z-index:99; display:flex; justify-content:center; align-items:center; }
    </style>
</head>
<body>
    <div id="loader" class="overlay d-none">
        <div class="text-center">
            <div class="spinner-border text-accent" style="width: 3rem; height: 3rem;"></div>
            <h4 class="mt-3">Op-Tech Bot is Hunting...</h4>
            <p class="text-muted">Scanning DIBBS & Analyzing Opportunities</p>
        </div>
    </div>

    <nav class="navbar navbar-dark bg-dark border-bottom border-secondary mb-4">
        <div class="container-fluid">
            <span class="navbar-brand mb-0 h1"><i class="bi bi-robot"></i> Edge Op-Tech <span class="text-accent">Dashboard v2.0</span></span>
            <div class="d-flex">
                 <button class="btn btn-outline-light btn-sm me-2" onclick="showWatchlist()"><i class="bi bi-star-fill"></i> Watchlist</button>
            </div>
        </div>
    </nav>

    <div class="container-fluid px-4">
        <div class="row">
            <div class="col-md-3">
                <div class="card p-3 mb-3">
                    <h5 class="text-accent"><i class="bi bi-search"></i> Opportunity Scanner</h5>
                    <div class="mb-2">
                        <label class="small text-muted">FSC / JCP Category</label>
                        <input type="text" id="fsc" class="form-control bg-dark text-light border-secondary" value="5310">
                    </div>
                    <div class="mb-2">
                        <label class="small text-muted">Keyword (Optional)</label>
                        <input type="text" id="key" class="form-control bg-dark text-light border-secondary" placeholder="e.g. PIN">
                    </div>
                    <div class="mb-3">
                        <label class="small text-muted">Scan Depth (Pages)</label>
                        <input type="number" id="pg" class="form-control bg-dark text-light border-secondary" value="1" max="10">
                    </div>
                    <button onclick="runScan()" class="btn btn-primary w-100 fw-bold">LAUNCH BOT</button>
                </div>

                <div class="card p-3">
                    <h5 class="text-accent"><i class="bi bi-calculator"></i> Bid Calculator</h5>
                    <div class="input-group mb-2">
                        <span class="input-group-text bg-secondary border-secondary text-light">$</span>
                        <input type="number" id="cost" class="form-control bg-dark text-light border-secondary" placeholder="Material Cost">
                    </div>
                    <div class="input-group mb-2">
                        <span class="input-group-text bg-secondary border-secondary text-light">$</span>
                        <input type="number" id="labor" class="form-control bg-dark text-light border-secondary" placeholder="Labor/Ship">
                    </div>
                    <div class="input-group mb-3">
                        <span class="input-group-text bg-secondary border-secondary text-light">%</span>
                        <input type="number" id="margin" class="form-control bg-dark text-light border-secondary" value="30">
                    </div>
                    <button onclick="calcBid()" class="btn btn-outline-success w-100">Calculate Bid Price</button>
                    <div id="calcResult" class="mt-2 text-center fw-bold text-success"></div>
                </div>
            </div>

            <div class="col-md-9">
                <div class="card p-3 h-100">
                    <div class="d-flex justify-content-between mb-3 align-items-center">
                        <h5 id="listTitle">Live Opportunities</h5>
                        <span class="badge bg-secondary" id="countBadge">0 Found</span>
                    </div>
                    <div class="table-responsive" style="height: 75vh; overflow:auto;">
                        <table class="table table-hover align-middle" id="resTable">
                            <thead class="table-dark sticky-top">
                                <tr>
                                    <th>AI Tag</th>
                                    <th>RFQ</th>
                                    <th>NSN / Item</th>
                                    <th>Qty</th>
                                    <th>Sourcing Tools</th>
                                    <th>Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr><td colspan="6" class="text-center p-5 text-muted">Ready to hunt. Enter criteria and Launch Bot.</td></tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    </div>

<script>
let currentData = [];

async function runScan() {
    document.getElementById('loader').classList.remove('d-none');
    const payload = {
        fsc: document.getElementById('fsc').value,
        key: document.getElementById('key').value,
        pg: document.getElementById('pg').value
    };

    try {
        const res = await fetch('/api/scan', {
            method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        currentData = data;
        renderTable(data);
        document.getElementById('countBadge').innerText = data.length + " Found";
    } catch(e) { alert("Error: " + e); }
    document.getElementById('loader').classList.add('d-none');
}

function renderTable(data) {
    const tbody = document.querySelector('#resTable tbody');
    tbody.innerHTML = '';
    
    if(data.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="text-center">No results found.</td></tr>';
        return;
    }
    
    data.forEach(row => {
        let tagHtml = '<span class="text-muted small">Standard</span>';
        if(row.Tag.includes("Micro")) tagHtml = '<span class="tag-micro"><i class="bi bi-gear-fill"></i> Micro-Mfg</span>';
        if(row.Tag.includes("Obsolescence")) tagHtml = '<span class="tag-obs"><i class="bi bi-gem"></i> Obsolescence</span>';

        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>${tagHtml}</td>
            <td><a href="${row.Link}" target="_blank" class="text-accent text-decoration-none fw-bold">${row.RFQ}</a></td>
            <td>
                <div class="fw-bold">${row.NSN}</div>
                <div class="small text-light">${row.Nomenclature}</div>
            </td>
            <td>${row.Qty}</td>
            <td>
                <div class="btn-group btn-group-sm">
                    <button onclick="searchExt('ebay', '${row.NSN}')" class="btn btn-outline-secondary">eBay</button>
                    <button onclick="searchExt('google', '${row.NSN} ${row.Nomenclature}')" class="btn btn-outline-secondary">Google</button>
                </div>
            </td>
            <td>
                <button onclick="addToWatchlist('${row.RFQ}', '${row.NSN}')" class="btn btn-sm btn-outline-warning"><i class="bi bi-star"></i> Save</button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

async function addToWatchlist(rfq, nsn) {
    await fetch('/api/watchlist/add', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({rfq, nsn, date: new Date().toLocaleDateString()})
    });
    alert("Saved to Watchlist!");
}

async function showWatchlist() {
    const res = await fetch('/api/watchlist');
    const data = await res.json();
    // Simple render for watchlist (re-using table for now)
    document.getElementById('listTitle').innerText = "My Saved Opportunities";
    // In a real SaaS, this would be a separate view. For MVP, we alert or console.
    alert("Watchlist contains " + data.length + " items. (Check database file)");
}

function searchExt(type, query) {
    let url = "";
    if(type === 'ebay') url = "https://www.ebay.com/sch/i.html?_nkw=" + encodeURIComponent(query);
    if(type === 'google') url = "https://www.google.com/search?q=" + encodeURIComponent(query);
    window.open(url, '_blank');
}

function calcBid() {
    const cost = parseFloat(document.getElementById('cost').value) || 0;
    const labor = parseFloat(document.getElementById('labor').value) || 0;
    const margin = parseFloat(document.getElementById('margin').value) || 0;
    
    if(cost === 0) return;
    
    const totalCost = cost + labor;
    const sellPrice = totalCost / (1 - (margin / 100));
    const profit = sellPrice - totalCost;
    
    document.getElementById('calcResult').innerHTML = `
        Bid Price: $${sellPrice.toFixed(2)} <br>
        <span class="small text-muted">Profit: $${profit.toFixed(2)}</span>
    `;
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

@app.route('/api/watchlist/add', methods=['POST'])
def api_watch_add():
    item = request.json
    db = load_db()
    # Avoid duplicates
    if not any(x['rfq'] == item['rfq'] for x in db['watchlist']):
        db['watchlist'].append(item)
        save_db(db)
    return jsonify({"status": "saved"})

@app.route('/api/watchlist', methods=['GET'])
def api_watch_get():
    return jsonify(load_db()['watchlist'])

if __name__ == '__main__':
    url = "http://127.0.0.1:5000"
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app.run(host='0.0.0.0', port=5000)
