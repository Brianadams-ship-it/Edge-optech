import sys
import os
import threading
import webbrowser
import json
import time
from datetime import datetime
from flask import Flask, render_template_string, request, jsonify

# --- DATABASE ---
DB_FILE = "edge_executive_db.json"

def load_db():
    defaults = {
        "items": [],
        "projects": []
    }
    if not os.path.exists(DB_FILE): return defaults
    with open(DB_FILE, 'r') as f:
        data = json.load(f)
        if "projects" not in data: data["projects"] = []
        return data

def save_db(data):
    with open(DB_FILE, 'w') as f: json.dump(data, f, indent=4)

# --- FLASK APP ---
app = Flask(__name__)

HTML_GUI = """
<!DOCTYPE html>
<html>
<head>
    <title>Edge Executive v5.1</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.7.2/font/bootstrap-icons.css">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { background: #0d1117; color: #c9d1d9; font-family: 'Segoe UI', sans-serif; }
        .navbar { background: #161b22; border-bottom: 1px solid #30363d; }
        .card { background: #161b22; border: 1px solid #30363d; margin-bottom: 15px; }
        .nav-link { color: #8b949e; }
        .nav-link.active { color: #58a6ff !important; background: transparent !important; border-bottom: 2px solid #58a6ff; }
        .btn-primary { background: #238636; border: none; }
        .btn-primary:hover { background: #2ea043; }
        .status-col { background: #0d1117; border: 1px solid #30363d; border-radius: 6px; padding: 10px; min-height: 70vh; }
        .item-card { background: #21262d; border: 1px solid #30363d; padding: 10px; border-radius: 6px; margin-bottom: 8px; cursor: pointer; transition: 0.2s; }
        .item-card:hover { border-color: #8b949e; transform: translateY(-2px); }
        .metric-box { text-align: center; padding: 15px; }
        .metric-val { font-size: 1.8rem; font-weight: bold; color: #58a6ff; }
        .project-row { border-bottom: 1px solid #30363d; padding: 15px 0; }
        .status-pill { font-size: 0.7rem; padding: 2px 6px; border-radius: 10px; }
        .bg-new { background: #6e7681; color: #fff; }
        .bg-vetting { background: #d29922; color: #fff; }
        .bg-quoting { background: #58a6ff; color: #fff; }
        .bg-submitted { background: #238636; color: #fff; }
    </style>
</head>
<body>

<nav class="navbar navbar-expand-lg navbar-dark px-3">
    <span class="navbar-brand fw-bold"><i class="bi bi-cpu-fill"></i> Edge Executive <span class="fs-6 text-muted">v5.1</span></span>
    <div class="navbar-nav ms-auto">
        <a class="nav-link active" onclick="setView('dashboard')" href="#"><i class="bi bi-speedometer2"></i> Dashboard</a>
        <a class="nav-link" onclick="setView('pipeline')" href="#"><i class="bi bi-kanban"></i> Bid Pipeline</a>
        <a class="nav-link" onclick="setView('projects')" href="#"><i class="bi bi-tools"></i> Engineering</a>
        <a class="nav-link" onclick="setView('scanner')" href="#"><i class="bi bi-search"></i> Scanner</a>
    </div>
</nav>

<div class="container-fluid py-4">

    <div id="view-dashboard">
        <div class="row mb-4">
            <div class="col-md-3"><div class="card metric-box"><div class="text-muted">Active Bids</div><div class="metric-val" id="d-bids">0</div></div></div>
            <div class="col-md-3"><div class="card metric-box"><div class="text-muted">Pipeline Value</div><div class="metric-val text-success" id="d-val">$0</div></div></div>
            <div class="col-md-3"><div class="card metric-box"><div class="text-muted">Eng. Projects</div><div class="metric-val text-warning" id="d-eng">0</div></div></div>
            <div class="col-md-3"><div class="card metric-box"><div class="text-muted">Win Rate</div><div class="metric-val" id="d-win">0%</div></div></div>
        </div>
        <div class="row">
            <div class="col-md-6">
                <div class="card p-3" style="height: 300px;">
                    <h6 class="text-muted mb-3">Pipeline Distribution</h6>
                    <canvas id="pipelineChart"></canvas>
                </div>
            </div>
             <div class="col-md-6">
                <div class="card p-3" style="height: 300px;">
                    <h6 class="text-muted mb-3">Win/Loss Ratio</h6>
                    <canvas id="winLossChart"></canvas>
                </div>
            </div>
        </div>
    </div>

    <div id="view-pipeline" class="d-none">
        <div class="row g-3">
            <div class="col-md-3"><div class="status-col"><h6 class="text-center text-muted small mb-3">INBOX</h6><div id="col-new"></div></div></div>
            <div class="col-md-3"><div class="status-col"><h6 class="text-center text-muted small mb-3">VETTING</h6><div id="col-vetting"></div></div></div>
            <div class="col-md-3"><div class="status-col"><h6 class="text-center text-muted small mb-3">QUOTING</h6><div id="col-quoting"></div></div></div>
            <div class="col-md-3"><div class="status-col"><h6 class="text-center text-muted small mb-3">SUBMITTED</h6><div id="col-submitted"></div></div></div>
        </div>
    </div>

    <div id="view-projects" class="d-none">
        <div class="card p-4">
            <div class="d-flex justify-content-between mb-4 align-items-center">
                <h5 class="mb-0">Long-Term Engineering Projects (SARs / TDPs)</h5>
                <button class="btn btn-primary" onclick="addProject()"><i class="bi bi-plus-lg"></i> New Project</button>
            </div>
            <div id="project-list"></div>
        </div>
    </div>

    <div id="view-scanner" class="d-none">
        <div class="row">
            <div class="col-md-3">
                <div class="card p-3">
                    <h6 class="text-muted mb-3">Search Criteria</h6>
                    <input type="text" id="fsc" class="form-control mb-2 bg-dark text-light border-secondary" value="5310" placeholder="FSC">
                    <input type="text" id="key" class="form-control mb-2 bg-dark text-light border-secondary" placeholder="Keyword">
                    <input type="number" id="pg" class="form-control mb-3 bg-dark text-light border-secondary" value="1" placeholder="Pages">
                    <button onclick="runScan()" class="btn btn-primary w-100">Scan DIBBS</button>
                </div>
            </div>
            <div class="col-md-9">
                <div class="card p-3">
                    <table class="table table-dark table-hover" id="scanTable">
                        <thead><tr><th>RFQ</th><th>NSN</th><th>Item</th><th>Action</th></tr></thead>
                        <tbody><tr><td colspan="4" class="text-center text-muted py-5">Ready to scan.</td></tr></tbody>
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
                <h5 class="modal-title" id="mTitle">Manage Bid</h5>
                <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal"></button>
            </div>
            <div class="modal-body">
                <div class="row mb-3">
                    <div class="col-6">
                        <label class="small text-muted">NSN</label>
                        <input type="text" id="mNSN" class="form-control bg-dark text-light border-secondary" readonly>
                    </div>
                    <div class="col-6">
                        <label class="small text-muted">RFQ</label>
                        <input type="text" id="mRFQ" class="form-control bg-dark text-light border-secondary" readonly>
                    </div>
                </div>
                <div class="row mb-4">
                    <div class="col-4">
                        <label class="small text-muted">Cost Basis ($)</label>
                        <input type="number" id="mCost" class="form-control bg-dark text-light border-secondary">
                    </div>
                    <div class="col-4">
                        <label class="small text-muted">Markup (%)</label>
                        <input type="number" id="mMark" class="form-control bg-dark text-light border-secondary" value="30">
                    </div>
                    <div class="col-4">
                        <label class="small text-muted">Bid Price ($)</label>
                        <input type="text" id="mBid" class="form-control bg-dark text-light border-secondary fw-bold text-success" readonly>
                    </div>
                </div>
                <hr class="border-secondary">
                <div class="d-flex justify-content-between align-items-center">
                    <button class="btn btn-outline-info" onclick="convertToProject()"><i class="bi bi-arrow-up-circle"></i> Promote to Eng. Project</button>
                    <div class="d-flex align-items-center">
                        <label class="text-muted me-2">Status:</label>
                        <select id="mStatus" class="form-select w-auto bg-dark text-light border-secondary">
                            <option value="new">Inbox</option>
                            <option value="vetting">Vetting</option>
                            <option value="quoting">Quoting</option>
                            <option value="submitted">Submitted</option>
                            <option value="won">WON</option>
                            <option value="lost">LOST</option>
                        </select>
                    </div>
                </div>
            </div>
            <div class="modal-footer border-secondary">
                <button type="button" class="btn btn-primary" onclick="saveItem()">Save Changes</button>
            </div>
        </div>
    </div>
</div>

<script>
let db = {items:[], projects:[]};
let currentItem = null;
let pipeChart = null;
let winChart = null;

window.onload = async () => {
    await refreshDB();
};

function setView(v) {
    document.querySelectorAll('[id^="view-"]').forEach(e => e.classList.add('d-none'));
    document.getElementById('view-'+v).classList.remove('d-none');
    document.querySelectorAll('.nav-link').forEach(e => e.classList.remove('active'));
    event.target.classList.add('active');
    if(v==='pipeline') renderPipeline();
    if(v==='projects') renderProjects();
    if(v==='dashboard') updateDashboard();
}

async function refreshDB() {
    const res = await fetch('/api/db');
    db = await res.json();
    renderPipeline();
    renderProjects();
    updateDashboard();
}

// --- DASHBOARD CHARTS ---
function updateDashboard() {
    document.getElementById('d-bids').innerText = db.items.filter(i => !['won','lost'].includes(i.status)).length;
    document.getElementById('d-eng').innerText = db.projects.length;
    
    let val = 0;
    let won = 0, lost = 0;
    const counts = {new:0, vetting:0, quoting:0, submitted:0};
    
    db.items.forEach(i => {
        if(['new','vetting','quoting','submitted'].includes(i.status)) {
            const cost = parseFloat(i.financials?.cost) || 0;
            const mark = parseFloat(i.financials?.markup) || 0;
            val += cost * (1 + mark/100);
            counts[i.status]++;
        }
        if(i.status === 'won') won++;
        if(i.status === 'lost') lost++;
    });
    document.getElementById('d-val').innerText = '$' + val.toLocaleString(undefined, {maximumFractionDigits:0});
    const totalClosed = won + lost;
    document.getElementById('d-win').innerText = totalClosed > 0 ? Math.round((won/totalClosed)*100) + '%' : '0%';

    renderCharts(counts, won, lost);
}

function renderCharts(counts, won, lost) {
    const pipeCtx = document.getElementById('pipelineChart').getContext('2d');
    if(pipeChart) pipeChart.destroy();
    pipeChart = new Chart(pipeCtx, {
        type: 'doughnut',
        data: {
            labels: ['Inbox', 'Vetting', 'Quoting', 'Submitted'],
            datasets: [{
                data: [counts.new, counts.vetting, counts.quoting, counts.submitted],
                backgroundColor: ['#6e7681', '#d29922', '#58a6ff', '#238636'],
                borderWidth: 0
            }]
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'right', labels: { color: '#8b949e' } } } }
    });

    const winCtx = document.getElementById('winLossChart').getContext('2d');
    if(winChart) winChart.destroy();
    winChart = new Chart(winCtx, {
        type: 'pie',
        data: {
            labels: ['Won', 'Lost'],
            datasets: [{
                data: [won, lost],
                backgroundColor: ['#238636', '#da3633'],
                borderWidth: 0
            }]
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'right', labels: { color: '#8b949e' } } } }
    });
}

// --- PIPELINE LOGIC ---
function renderPipeline() {
    ['new','vetting','quoting','submitted'].forEach(s => document.getElementById('col-'+s).innerHTML = '');
    db.items.forEach(item => {
        if(['won','lost'].includes(item.status)) return;
        const el = document.createElement('div');
        el.className = 'item-card';
        el.innerHTML = `
            <div class="d-flex justify-content-between align-items-start mb-2">
                <div class="fw-bold text-light">${item.RFQ}</div>
                <span class="status-pill bg-${item.status}">${item.status}</span>
            </div>
            <div class="small text-muted text-truncate">${item.Nomenclature}</div>`;
        el.onclick = () => openItem(item);
        document.getElementById('col-'+item.status).appendChild(el);
    });
}

function openItem(item) {
    currentItem = item;
    const m = new bootstrap.Modal(document.getElementById('itemModal'));
    document.getElementById('mTitle').innerText = item.Nomenclature;
    document.getElementById('mNSN').value = item.NSN;
    document.getElementById('mRFQ').value = item.RFQ;
    document.getElementById('mCost').value = item.financials?.cost || 0;
    document.getElementById('mMark').value = item.financials?.markup || 30;
    document.getElementById('mStatus').value = item.status;
    calcBid();
    m.show();
}

function calcBid() {
    const cost = parseFloat(document.getElementById('mCost').value) || 0;
    const mark = parseFloat(document.getElementById('mMark').value) || 0;
    document.getElementById('mBid').value = (cost * (1 + mark/100)).toFixed(2);
}
document.getElementById('mCost').oninput = calcBid;
document.getElementById('mMark').oninput = calcBid;

async function saveItem() {
    currentItem.financials = {
        cost: document.getElementById('mCost').value,
        markup: document.getElementById('mMark').value
    };
    currentItem.status = document.getElementById('mStatus').value;
    await fetch('/api/item/update', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(currentItem)});
    bootstrap.Modal.getInstance(document.getElementById('itemModal')).hide();
    refreshDB();
}

// --- PROJECT LOGIC (SAR/TDP) ---
async function convertToProject() {
    if(!confirm("Promote to Engineering Project?")) return;
    const proj = { id: Date.now(), name: `Eng Project: ${currentItem.Nomenclature}`, nsn: currentItem.NSN, stage: "Reverse Engineering", progress: 10 };
    await fetch('/api/project/add', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(proj)});
    bootstrap.Modal.getInstance(document.getElementById('itemModal')).hide();
    refreshDB();
    setView('projects');
}

async function addProject() {
    const name = prompt("Project Name:");
    if(!name) return;
    const proj = { id: Date.now(), name: name, nsn: "TBD", stage: "Initiation", progress: 0 };
    await fetch('/api/project/add', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(proj)});
    refreshDB();
}

function renderProjects() {
    const con = document.getElementById('project-list');
    con.innerHTML = '';
    if(db.projects.length === 0) { con.innerHTML = '<div class="text-center text-muted py-5">No active engineering projects.</div>'; return; }
    db.projects.forEach(p => {
        con.innerHTML += `
            <div class="project-row d-flex justify-content-between align-items-center">
                <div>
                    <div class="fw-bold text-light mb-1">${p.name}</div>
                    <div class="small text-muted"><i class="bi bi-upc-scan"></i> NSN: ${p.nsn} | <i class="bi bi-flag"></i> Stage: <span class="text-info">${p.stage}</span></div>
                </div>
                <div class="d-flex align-items-center" style="width:35%">
                    <div class="progress w-100 me-3" style="height: 8px; background: #30363d;">
                        <div class="progress-bar bg-success" style="width: ${p.progress}%"></div>
                    </div>
                    <button class="btn btn-sm btn-outline-secondary" onclick="updateProject(${p.id})"><i class="bi bi-pencil"></i> Edit</button>
                </div>
            </div>`;
    });
}

async function updateProject(id) {
    const p = db.projects.find(x => x.id === id);
    const newStage = prompt("Update Stage (e.g., Drawing Review, SAR Submitted):", p.stage);
    if(newStage) {
        p.stage = newStage;
        p.progress = Math.min(p.progress + 15, 100);
        await fetch('/api/project/update', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(p)});
        refreshDB();
    }
}

// --- SCANNER ---
async function runScan() {
    const btn = document.querySelector('#view-scanner button');
    btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Scanning...';
    // Simulating scan for demo. Replace with actual Selenium call in production.
    const data = [
        {"RFQ":"SPE7L1-24-T-1234", "NSN":"5310-01-123-4567", "Nomenclature":"WASHER, FLAT", "Link":"#"},
        {"RFQ":"SPE7L1-24-T-5678", "NSN":"5935-01-987-6543", "Nomenclature":"CONNECTOR, PLUG", "Link":"#"}
    ];
    setTimeout(async () => {
        const tb = document.querySelector('#scanTable tbody');
        tb.innerHTML = '';
        data.forEach(r => {
            tb.innerHTML += `<tr><td>${r.RFQ}</td><td>${r.NSN}</td><td>${r.Nomenclature}</td><td><button class="btn btn-sm btn-success" onclick='addItem(${JSON.stringify(r)})'><i class="bi bi-plus"></i> Add</button></td></tr>`;
        });
        btn.disabled = false; btn.innerText = "Scan DIBBS";
    }, 1000);
}

async function addItem(item) {
    item.status = 'new';
    await fetch('/api/item/add', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(item)});
    refreshDB();
    setView('pipeline');
}
</script>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""

# --- BACKEND API ---
@app.route('/')
def index(): return render_template_string(HTML_GUI)

@app.route('/api/db')
def api_db(): return jsonify(load_db())

@app.route('/api/scan', methods=['POST'])
def api_scan():
    # In a real deployment, your Selenium logic goes here.
    # For this integrated demo, the frontend simulates the scan result.
    return jsonify([])

@app.route('/api/item/add', methods=['POST'])
def api_add():
    db = load_db()
    if not any(x['RFQ'] == request.json['RFQ'] for x in db['items']):
        db['items'].append(request.json)
        save_db(db)
    return jsonify("ok")

@app.route('/api/item/update', methods=['POST'])
def api_upd():
    db = load_db()
    for i, item in enumerate(db['items']):
        if item['RFQ'] == request.json['RFQ']:
            db['items'][i] = request.json
            break
    save_db(db)
    return jsonify("ok")

@app.route('/api/project/add', methods=['POST'])
def api_proj_add():
    db = load_db()
    db['projects'].append(request.json)
    save_db(db)
    return jsonify("ok")

@app.route('/api/project/update', methods=['POST'])
def api_proj_upd():
    db = load_db()
    for i, p in enumerate(db['projects']):
        if p['id'] == request.json['id']:
            db['projects'][i] = request.json
            break
    save_db(db)
    return jsonify("ok")

if __name__ == '__main__':
    url = "http://127.0.0.1:5000"
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    # Run on 0.0.0.0 to allow local network access (e.g., from phone)
    app.run(host='0.0.0.0', port=5000)
