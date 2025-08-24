# Hyperdrive (Algorand crowdfunding) — Full‑stack prototype

**Stack:** Flask (Python), SQLite (SQLAlchemy), Tailwind (CDN), WalletConnect (Pera & Defly), PyTeal + py-algorand-sdk

> The stateful smart contract is provided in `crowdfunding_contract.py` and is used **as-is** with no logic changes.

## Features

- Landing page with animated rocket logo, How it works, FAQ
- Pitch deck cards (name, creator, category, goal, token pool, rate)
- Create Project form (no admin approval)
- Wallet connect (Pera & Defly)
- End-to-end flows:
  - Build unsigned transactions server-side for:
    - App create
    - Setup (2% deposit + ASA seed)
    - Opt-in, Contribute, Claim, Withdraw, Refund, Reclaim, Sweep (success/failed), Close Vault
  - Front-end signs with wallet and submits to backend to broadcast
  - On-chain state fetch to show `goal`, `raised`, `funded`
- Config via `.env`

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set ADMIN_ADDRESS (base32), optionally ALGOD_URL/ALGOD_TOKEN
python app.py
# open http://127.0.0.1:8000
```

### Notes

- **Rate units:** The contract expects `KEY_RATE` as *tokens per 1e6 microAlgos*. In the form we collect "tokens per ALGO". For simplicity, we store `rate_per_algo` and pass it directly as `per 1e6` (1 ALGO = 1e6 microAlgos), so make sure your input is consistent (1 ALGO unit multiplier).
- **Deposit:** Calculated server-side as 2% of goal (microAlgos) and enforced by the contract in the `setup` group.
- **ASA safety:** Contract requires ASA not default frozen, and no freeze/clawback addresses.

### API (selected)

- `POST /api/projects` — create project
- `POST /api/projects/<id>/tx/create_app` — unsigned ApplicationCreate
- `POST /api/projects/<id>/tx/setup` — unsigned 3‑txn group (deposit, "setup", seed ASA)
- `POST /api/projects/<id>/tx/contribute` — unsigned 2‑txn group
- `POST /api/submit` — broadcast signed group
- `GET /api/projects/<id>/onchain` — read global state

---

**Security disclaimer:** This is a prototype. Review and harden CORS, input validation, error handling, rate limits, and production secrets before mainnet use.
