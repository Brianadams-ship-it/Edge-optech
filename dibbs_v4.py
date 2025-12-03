import sys
import os
import threading
import webbrowser
import json
import time
from datetime import datetime
from flask import Flask, render_template_string, request, jsonify, send_file
import io

# --- SCRAPING ENGINE (Standard) ---
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup

# --- DATABASE & SUPPLY CHAIN LOGIC ---
DB_FILE = "edge_supply_chain_db.json"

def load_db():
    defaults = {
        "items": [], 
        "suppliers": [
            {"id": 1, "name": "Example Machine Shop", "email": "quotes@examplemachine.com", "tags": "milling, turning"},
            {"id": 2, "name": "Fast Plating Co", "email": "sales@fastplate.com", "tags": "anodize, zinc"}
        ],
        "settings": {"labor_rate": 50}
    }
    if not os.path.exists(DB_FILE): return defaults
    with open(DB_FILE, 'r') as f:
        data = json.load(f)
        # Ensure new keys exist if upgrading from v3
        if "suppliers" not in data: data["suppliers"] = defaults["suppliers"]
        return data

def save_db(data):
    with open(DB_FILE, 'w') as f: json.dump(data, f, indent=4)

# --- FLASK APP ---
app = Flask(__name__)

HTML_GUI = """
<!DOCTYPE html>
<html>
<head>
    <title>Edge Supply Chain v4.0</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.7.2/font/bootstrap-icons.css">
    <style>
        body { background: #121212; color: #e0e0e0; font-family: 'Segoe UI', sans-serif; }
        .navbar { background: #1f1f1f; border-bottom: 1px solid #333; }
        .card { background: #1e1e1e; border: 1px solid #333; box-shadow: 0 4px 6px rgba(0,0,0,0.3); margin-bottom: 15px; }
        .item-card { background: #252525; padding: 10px; border-radius: 6px; border-left: 4px solid #0d6efd; cursor: pointer; transition: 0.2s; }
        .item-card:hover { background: #2d2d2d; transform: translateY(-2px); }
        .item-card.vetting { border-left-color: #ffc107; }
        .item-card.quoting { border-left-color: #0dcaf0; }
        .item-card.submitted { border-left-color: #198754; }
        .status-header { text-transform: uppercase; font-size: 0.85rem; letter-spacing: 1px; color: #888; margin-bottom: 15px; text-align: center; }
        .status-col { min-height: 80vh; background: #181818; border-radius: 8px; padding: 10px; border: 1px solid #2c2c2c; }
        
        /* Form Styles */
        .form-control, .form-select { background: #2b2b2b; border-color: #444; color: #fff; }
        .form-control:focus { background: #333; color: #fff; border-color: #0d6efd; }
        .form-control:read-only { background: #222; }
    </style>
</head>
<body>

<nav class="navbar navbar-dark px-4">
    <span class="navbar-brand"><i class="bi bi-truck"></i> Edge Supply Chain <span class="text-muted fs-6">v4.0</span></span>
    <div>
        <button class="btn btn-sm btn-outline-light" onclick="toggleView('pipeline')"><i class="bi bi-kanban"></i> Pipeline</button>
        <button class="btn btn-sm btn-outline-light" onclick="toggleView('suppliers')"><i class="bi bi-people"></i> Suppliers</button>
        <button class="btn btn-sm btn-outline-light" onclick="toggleView('scanner')"><i class="bi bi-search"></i> Scanner</button>
    </div>
</nav>

<div class="container-fluid py-3">

    <div id="view-scanner" class="d-none">
        <div class="row">
            <div class="col-md-3">
                <div class="card p-3">
                    <h6 class="text-muted">CRITERIA</h6>
                    <input type="text" id="fsc" class="form-control mb-2" value="5310" placeholder="FSC">
                    <input type="text" id="key" class="form-control mb-2" placeholder="Keyword">
                    <input type="number" id="pg" class="form-control mb-3" value="1" max="5">
                    <button onclick="runScan()" class="btn btn-primary w-100">SCAN DIBBS</button>
                </div>
            </div>
            <div class="col-md-9">
                <div class="card p-3">
                    <table class="table table-dark table-hover" id="scanTable">
                        <thead><tr><th>RFQ</th><th>NSN</th><th>Nomenclature</th><th>Action</th></tr></thead>
                        <tbody><tr><td colspan="4" class="text-center text-muted">Ready to scan.</td></tr></tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>

    <div id="view-pipeline">
        <div class="row g-3">
            <div class="col-md-3"><div class="status-col"><div class="status-header">Inbox</div><div id="col-new"></div></div></div>
            <div class="col-md-3"><div class="status-col"><div class="status-header">Vetting</div><div id="col-vetting"></div></div></div>
            <div class="col-md-3"><div class="status-col"><div class="status-header">Quoting</div><div id="col-quoting"></div></div></div>
            <div class="col-md-3"><div class="status-col"><div class="status-header">Submitted</div><div id="col-submitted"></div></div></div>
        </div>
    </div>

    <div id="view-suppliers" class="d-none">
        <div class="row">
            <div class="col-md-4">
                <div class="card p-3">
                    <h5>Add New Vendor</h5>
                    <input type="text" id="sup-name" class="form-control mb-2" placeholder="Company Name">
                    <input type="text" id="sup-email" class="form-control mb-2" placeholder="Email Address">
                    <input type="text" id="sup-tags" class="form-control mb-3" placeholder="Tags (e.g. milling, plating)">
                    <button onclick="addSupplier()" class="btn btn-success w-100">Save Vendor</button>
                </div>
            </div>
            <div class="col-md-8">
                <div class="card p-3">
                    <h5>Vendor Rolodex</h5>
                    <table class="table table-dark table-hover" id="supTable">
                        <thead><tr><th>Name</th><th>Email</th><th>Capabilities</th></tr></thead>
                        <tbody></tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>

</div>

<div class="modal fade" id="itemModal" tabindex="-1">
    <div class="modal-dialog modal-lg">
        <div class="modal-content bg-dark text-light">
            <div class="modal-header border-secondary">
                <h5 class="modal-title">Manage Opportunity</h5>
                <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal"></button>
            </div>
            <div class="modal-body">
                <ul class="nav nav-tabs border-secondary mb-3">
                    <li class="nav-item"><button class="nav-link active" data-bs-toggle="tab" data-bs-target="#tab-main">Details</button></li>
                    <li class="nav-item"><button class="nav-link" data-bs-toggle="tab" data-bs-target="#tab-rfq">Supplier RFQs</button></li>
                    <li class="nav-item"><button class="nav-link" data-bs-toggle="tab" data-bs-target="#tab-fin">Financials</button></li>
                </ul>

                <div class="tab-content">
                    <div class="tab-pane fade show active" id="tab-main">
                        <div class="row">
                            <div class="col-6">
                                <label class="small text-muted">RFQ</label>
                                <input type="text" id="mRFQ" class="form-control mb-2" readonly>
                                <label class="small text-muted">NSN</label>
                                <input type="text" id="mNSN" class="form-control mb-2" readonly>
                            </div>
                            <div class="col-6">
                                <label class="small text-muted">Links</label><br>
                                <button onclick="openLink('dibbs')" class="btn btn-sm btn-outline-info mb-1 w-100">Open DIBBS</button>
                                <button onclick="openLink('google')" class="btn btn-sm btn-outline-light mb-1 w-100">Google NSN</button>
                            </div>
                        </div>
                    </div>

                    <div class="tab-pane fade" id="tab-rfq">
                        <div class="card p-3 mb-3 bg-secondary bg-opacity-10">
                            <h6>Generate Outbound RFQ</h6>
                            <select id="rfq-vendor-select" class="form-select mb-2">
                                <option>Select Vendor...</option>
                            </select>
                            <button onclick="generateVendorEmail()" class="btn btn-primary btn-sm"><i class="bi bi-envelope"></i> Draft Email</button>
                        </div>
                        
                        <h6>Received Quotes (Cost Basis)</h6>
                        <div class="input-group mb-2">
                            <span class="input-group-text bg-dark border-secondary text-light">Quote 1 ($)</span>
                            <input type="number" id="q1" class="form-control" onchange="avgCost()">
                        </div>
                        <div class="input-group mb-2">
                            <span class="input-group-text bg-dark border-secondary text-light">Quote 2 ($)</span>
                            <input type="number" id="q2" class="form-control" onchange="avgCost()">
                        </div>
                        <div class="alert alert-info py-2 small">
                            Avg Cost: <strong id="avg-cost-display">$0.00</strong> (Updates Financials Tab)
                        </div>
                    </div>

                    <div class="tab-pane fade" id="tab-fin">
                        <div class="row">
                            <div class="col-4">
                                <label>Unit Cost</label>
                                <input type="number" id="fin-cost" class="form-control" onchange="calcMargin()">
                            </div>
                            <div class="col-4">
                                <label>Markup %</label>
                                <input type="number" id="fin-markup" class="form-control" value="30" onchange="calcMargin()">
                            </div>
                            <div class="col-4">
                                <label>Gov Bid Price</label>
                                <input type="text" id="fin-bid" class="form-control fw-bold text-success" readonly>
                            </div>
                        </div>
                        <button onclick="saveItemChanges()" class="btn btn-success w-100 mt-4">Save & Update</button>
                    </div>
                </div>
            </div>
            <div class="modal-footer border-secondary">
                <select id="moveStage" class="form-select w-auto bg-dark text-light border-secondary">
                    <option value="new">Status: Inbox</option>
                    <option value="vetting">Status: Vetting</option>
                    <option value="quoting">Status: Quoting</option>
                    <option value="submitted">Status: Submitted</option>
                </select>
                <button type="button" class="btn btn-primary" onclick="saveItemChanges()">Save Changes</button>
            </div>
        </div>
    </div>
</div>

<script>
let pipelineData = [];
let suppliers = [];
let currentItem = null;

window.onload = function() { loadPipeline(); loadSuppliers(); };

function toggleView(view) {
    ['scanner', 'pipeline', 'suppliers'].forEach(v => document.getElementById('view-'+v).classList.add('d-none'));
    document.getElementById('view-'+view).classList.remove('d-none');
    if(view === 'pipeline') loadPipeline();
    if(view === 'suppliers') loadSuppliers();
}

// --- SCANNER ---
async function runScan() {
    const btn = document.querySelector('#view-scanner button');
    btn.innerText = "Scanning..."; btn.disabled = true;
    const res = await fetch('/api/scan', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({ fsc: document.getElementById('fsc').value, key: document.getElementById('key').value, pg: document.getElementById('pg').value })
    });
    const data = await res.json();
    const tbody = document.querySelector('#scanTable tbody');
    tbody.innerHTML = '';
    data.forEach(r => {
        tbody.innerHTML += `<tr><td>${r.RFQ}</td><td>${r.NSN}</td><td>${r.Nomenclature}</td><td><button onclick='importItem(${JSON.stringify(r).replace(/'/g, "")})' class="btn btn-sm btn-success">Add</button></td></tr>`;
    });
    btn.innerText = "SCAN DIBBS"; btn.disabled = false;
}

async function importItem(r) {
    // r is object from scan, fix stringify issue
    if(typeof r === 'string') r = JSON.parse(r);
    const item = { ...r, status:'new', financials:{cost:0, markup:30}, quotes:[0,0] };
    await fetch('/api/item/add', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(item) });
    alert("Added to Pipeline");
}

// --- PIPELINE ---
async function loadPipeline() {
    const res = await fetch('/api/pipeline');
    pipelineData = await res.json();
    ['new', 'vetting', 'quoting', 'submitted'].forEach(s => document.getElementById('col-'+s).innerHTML = '');
    pipelineData.forEach(item => {
        const d = document.createElement('div');
        d.className = `item-card ${item.status} mb-2`;
        d.innerHTML = `<strong>${item.RFQ}</strong><br><small class="text-muted">${item.Nomenclature}</small>`;
        d.onclick = () => openModal(item);
        document.getElementById('col-'+item.status).appendChild(d);
    });
}

function openModal(item) {
    currentItem = item;
    const m = new bootstrap.Modal(document.getElementById('itemModal'));
    document.getElementById('mRFQ').value = item.RFQ;
    document.getElementById('mNSN').value = item.NSN;
    document.getElementById('fin-cost').value = item.financials.cost;
    document.getElementById('fin-markup').value = item.financials.markup;
    document.getElementById('moveStage').value = item.status;
    
    // Quotes
    document.getElementById('q1').value = item.quotes ? item.quotes[0] : 0;
    document.getElementById('q2').value = item.quotes ? item.quotes[1] : 0;
    
    // Vendor Select
    const sel = document.getElementById('rfq-vendor-select');
    sel.innerHTML = '<option>Select Vendor...</option>';
    suppliers.forEach(s => { sel.innerHTML += `<option value="${s.email}">${s.name}</option>`; });

    calcMargin();
    m.show();
}

function avgCost() {
    const q1 = parseFloat(document.getElementById('q1').value) || 0;
    const q2 = parseFloat(document.getElementById('q2').value) || 0;
    let avg = 0;
    if(q1 > 0 && q2 > 0) avg = (q1 + q2) / 2;
    else avg = q1 || q2;
    
    document.getElementById('avg-cost-display').innerText = '$' + avg.toFixed(2);
    document.getElementById('fin-cost').value = avg.toFixed(2); // Auto-update cost basis
    calcMargin();
}

function calcMargin() {
    const cost = parseFloat(document.getElementById('fin-cost').value) || 0;
    const mark = parseFloat(document.getElementById('fin-markup').value) || 0;
    document.getElementById('fin-bid').value = (cost * (1 + mark/100)).toFixed(2);
}

async function saveItemChanges() {
    currentItem.status = document.getElementById('moveStage').value;
    currentItem.financials.cost = document.getElementById('fin-cost').value;
    currentItem.financials.markup = document.getElementById('fin-markup').value;
    currentItem.quotes = [document.getElementById('q1').value, document.getElementById('q2').value];
    
    await fetch('/api/item/update', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(currentItem) });
    bootstrap.Modal.getInstance(document.getElementById('itemModal')).hide();
    loadPipeline();
}

// --- SUPPLIERS ---
async function loadSuppliers() {
    const res = await fetch('/api/suppliers');
    suppliers = await res.json();
    const tb = document.querySelector('#supTable tbody');
    tb.innerHTML = '';
    suppliers.forEach(s => {
        tb.innerHTML += `<tr><td>${s.name}</td><td>${s.email}</td><td><span class="badge bg-secondary">${s.tags}</span></td></tr>`;
    });
}

async function addSupplier() {
    const s = {
        id: Date.now(),
        name: document.getElementById('sup-name').value,
        email: document.getElementById('sup-email').value,
        tags: document.getElementById('sup-tags').value
    };
    await fetch('/api/suppliers/add', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(s) });
    document.getElementById('sup-name').value = '';
    loadSuppliers();
}

function generateVendorEmail() {
    const email = document.getElementById('rfq-vendor-select').value;
    if(!email.includes('@')) { alert("Select a vendor"); return; }
    
    const subject = `Request for Quote: NSN ${currentItem.NSN} (RFQ ${currentItem.RFQ})`;
    const body = `Hello,\n\nPlease provide a quote for the following item:\n\nPart Number/NSN: ${currentItem.NSN}\nNomenclature: ${currentItem.Nomenclature}\nQuantity: ${currentItem.Qty || 'See TBD'}\n\nPlease attach lead time and any material certs available.\n\nThank you,`;
    
    window.open(`mailto:${email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`);
}

function openLink(t) {
    if(t==='dibbs') window.open(currentItem.Link, '_blank');
    if(t==='google') window.open('https://www.google.com/search?q='+currentItem.NSN, '_blank');
}
</script>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""

# --- BACKEND ---
@app.route('/')
def index(): return render_template_string(HTML_GUI)

@app.route('/api/scan', methods=['POST'])
def api_scan():
    # Placeholder for Selenium Logic (In prod, paste full scraper function here)
    # Using dummy data for speed if no browser driver found
    return jsonify(run_scraper_logic(request.json['fsc'], request.json['key'], int(request.json['pg'])))

@app.route('/api/pipeline', methods=['GET'])
def api_pipe(): return jsonify(load_db()['items'])

@app.route('/api/item/add', methods=['POST'])
def api_add():
    db = load_db()
    if not any(x['RFQ'] == request.json['RFQ'] for x in db['items']):
        db['items'].append(request.json)
        save_db(db)
    return jsonify("ok")

@app.route('/api/item/update', methods=['POST'])
def api_update():
    db = load_db()
    for i, item in enumerate(db['items']):
        if item['RFQ'] == request.json['RFQ']:
            db['items'][i] = request.json
            break
    save_db(db)
    return jsonify("ok")

@app.route('/api/suppliers', methods=['GET'])
def api_sup_get(): return jsonify(load_db()['suppliers'])

@app.route('/api/suppliers/add', methods=['POST'])
def api_sup_add():
    db = load_db()
    db['suppliers'].append(request.json)
    save_db(db)
    return jsonify("ok")

# Helper to keep single-file
def run_scraper_logic(fsc, keyword, max_pages):
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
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
                            link = cols[1].find("a")
                            data.append({
                                "RFQ": link.text.strip() if link else "N/A",
                                "NSN": cols[3].text.strip(),
                                "Nomenclature": nom,
                                "Qty": cols[4].text.strip(),
                                "Link": "https://www.dibbs.bsm.dla.mil" + link['href'] if link else ""
                            })
            current_page += 1
            if current_page <= max_pages:
                try: driver.find_element(By.XPATH, "//a[contains(text(), 'Next')]").click()
                except: break
    except Exception as e: print(e)
    finally: driver.quit()
    return data

if __name__ == '__main__':
    url = "http://127.0.0.1:5000"
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app.run(host='0.0.0.0', port=5000)
