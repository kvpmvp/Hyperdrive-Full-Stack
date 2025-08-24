import os
import json
from flask import Flask, render_template, request, redirect, url_for, jsonify
from dotenv import load_dotenv
from models import get_session_factory, Project
from algorand_utils import (
    build_create_app, build_setup_group, build_optin, build_contribute,
    build_claim, build_withdraw, build_refund, build_reclaim, build_sweep_success,
    build_sweep_failed, build_close_vault, submit_signed, wait_for_confirmation
)
from algosdk.v2client import algod

load_dotenv()

app = Flask(__name__, static_folder='static', template_folder='templates')
app.secret_key = os.environ.get("FLASK_SECRET", "dev-secret")
Session = get_session_factory()

def get_algod():
    url = os.environ.get("ALGOD_URL", "https://testnet-api.algonode.cloud")
    token = os.environ.get("ALGOD_TOKEN", "")
    port = os.environ.get("ALGOD_PORT", "")
    headers = {"X-API-Key": token} if token else {}
    full = f"{url}:{port}" if port else url
    return algod.AlgodClient(token, full, headers)

@app.route('/')
def index():
    s = Session()
    projects = s.query(Project).order_by(Project.created_at.desc()).all()
    return render_template('index.html', projects=projects)

@app.route('/create')
def create():
    return render_template('create.html')

@app.route('/project/<int:pid>')
def project_detail(pid):
    s = Session()
    p = s.query(Project).get(pid)
    if not p:
        return "Not found", 404
    return render_template('project_detail.html', p=p)

# ------------------ API ------------------

@app.route('/api/network/config')
def network_config():
    return jsonify({
        "algod_url": os.environ.get("ALGOD_URL", "https://testnet-api.algonode.cloud"),
        "algod_token": bool(os.environ.get("ALGOD_TOKEN", "")),
        "network": os.environ.get("NETWORK", "testnet"),
    })

@app.route('/api/projects', methods=['GET', 'POST'])
def api_projects():
    s = Session()
    if request.method == 'GET':
        arr = []
        for p in s.query(Project).order_by(Project.created_at.desc()).all():
            arr.append({
                "id": p.id, "name": p.name, "creator": p.creator, "category": p.category,
                "goal_algo": p.goal_algo, "token_pool": p.token_pool,
                "rate_per_algo": p.rate_per_algo, "app_id": p.app_id, "asa_id": p.asa_id,
            })
        return jsonify(arr)
    data = request.json or request.form
    p = Project(
        name=data.get('name','').strip(),
        creator=data.get('creator','').strip(),
        category=data.get('category','Other'),
        goal_algo=float(data.get('goal_algo', 0)),
        token_pool=int(data.get('token_pool', 0)),
        rate_per_algo=int(data.get('rate_per_algo', 0)),
        description=data.get('description',''),
        problem=data.get('problem',''),
        solution=data.get('solution',''),
        business_model=data.get('business_model',''),
        investment_ask=data.get('investment_ask',''),
        incentive_pool=data.get('incentive_pool',''),
        contact_email=data.get('contact_email',''),
        project_link=data.get('project_link',''),
        asa_id=int(data.get('asa_id', 0)),
        deadline_rounds=int(data.get('deadline_rounds', 0))
    )
    s.add(p); s.commit()
    return jsonify({"id": p.id})

@app.route('/api/projects/<int:pid>/update_onchain', methods=['POST'])
def update_onchain(pid):
    s = Session()
    p = s.query(Project).get(pid)
    if not p:
        return jsonify({"error": "not-found"}), 404
    data = request.json
    for k in ("app_id", "asa_id", "deadline_rounds"):
        if k in data:
            setattr(p, k, int(data[k]))
    s.commit()
    return jsonify({"ok": True})

@app.route('/api/projects/<int:pid>/tx/create_app', methods=['POST'])
def tx_create_app(pid):
    s = Session(); p = s.query(Project).get(pid)
    if not p:
        return jsonify({"error": "not-found"}), 404
    admin = os.environ.get("ADMIN_ADDRESS", "").strip()
    if not admin:
        return jsonify({"error": "SERVER_ADMIN_ADDRESS_NOT_SET"}), 400
    # Convert to microalgos and per-1e6 rate
    goal_micro = int(round(p.goal_algo * 1_000_000))
    rate_per_1e6 = int(round(p.rate_per_algo))  # tokens per ALGO -> if they put per ALGO, multiply by 1e6 here if needed
    # Here we assume rate_per_algo is tokens per ALGO; convert to per-1e6 microAlgos:
    rate_per_1e6 = p.rate_per_algo
    deadline_round = int(request.json.get("deadline_round", p.deadline_rounds or 0))
    res = build_create_app(admin, goal_micro, rate_per_1e6, deadline_round)
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/setup', methods=['POST'])
def tx_setup(pid):
    s = Session(); p = s.query(Project).get(pid)
    if not p:
        return jsonify({"error": "not-found"}), 404
    data = request.json
    app_id = int(data["app_id"])
    creator = data["creator_addr"]
    asa_id = int(data["asa_id"])
    # Compute deposit (2% of goal)
    goal_micro = int(round(p.goal_algo * 1_000_000))
    deposit = (goal_micro * 2) // 100
    # seed tokens amount must be >= goal*rate/1e6
    rate_per_1e6 = int(p.rate_per_algo)  # if stored per ALGO*1e6
    min_seed = (goal_micro * rate_per_1e6) // 1_000_000
    seed = int(data.get("seed_amount", min_seed))
    res = build_setup_group(app_id, creator, asa_id, goal_micro, rate_per_1e6, deposit, seed)
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/optin', methods=['POST'])
def tx_optin(pid):
    addr = (request.json or {}).get("addr")
    res = build_optin(int(request.json.get("app_id")), addr)
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/contribute', methods=['POST'])
def tx_contribute(pid):
    data = request.json
    res = build_contribute(int(data["app_id"]), data["addr"], int(data["amount_micro"]))
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/claim', methods=['POST'])
def tx_claim(pid):
    data = request.json
    res = build_claim(int(data["app_id"]), data["addr"], int(data["asa_id"]))
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/withdraw', methods=['POST'])
def tx_withdraw(pid):
    data = request.json
    res = build_withdraw(int(data["app_id"]), data["addr"])
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/refund', methods=['POST'])
def tx_refund(pid):
    data = request.json
    res = build_refund(int(data["app_id"]), data["addr"])
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/reclaim', methods=['POST'])
def tx_reclaim(pid):
    data = request.json
    res = build_reclaim(int(data["app_id"]), data["addr"])
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/sweep_success', methods=['POST'])
def tx_sweep_success(pid):
    data = request.json
    res = build_sweep_success(int(data["app_id"]), data["addr"])
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/sweep_failed', methods=['POST'])
def tx_sweep_failed(pid):
    data = request.json
    res = build_sweep_failed(int(data["app_id"]), data["addr"])
    return jsonify(res)

@app.route('/api/projects/<int:pid>/tx/close_vault', methods=['POST'])
def tx_close_vault(pid):
    data = request.json
    res = build_close_vault(int(data["app_id"]), data["addr"])
    return jsonify(res)

@app.route('/api/submit', methods=['POST'])
def api_submit():
    data = request.json
    res = submit_signed(data["signed"])
    return jsonify(res)

@app.route('/api/tx/<txid>')
def api_tx(txid):
    return jsonify(wait_for_confirmation(txid, timeout_rounds=40))

@app.route('/api/projects/<int:pid>/onchain')
def api_onchain(pid):
    s = Session(); p = s.query(Project).get(pid)
    if not p or not p.app_id:
        return jsonify({"error": "no-app"}), 400
    client = get_algod()
    app_info = client.application_info(p.app_id)
    gs = {}
    for kv in app_info.get("params",{}).get("global-state", []):
        key = kv["key"]
        bkey = base64.b64decode(key).decode('utf-8', errors='ignore')
        v = kv["value"]
        if v["type"] == 1:
            gs[bkey] = base64.b64decode(v["bytes"])
        else:
            gs[bkey] = v["uint"]
    return jsonify({
        "global": gs,
        "app_address": app_info.get("params",{}).get("creator",""),
    })

if __name__ == '__main__':
    # For local dev: waitress for production-ish server
    from waitress import serve
    port = int(os.environ.get("PORT", 8000))
    print(f"Hyperdrive running on http://127.0.0.1:{port}")
    serve(app, host='0.0.0.0', port=port)
