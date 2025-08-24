import os
import base64
from typing import List, Dict, Any, Optional

from algosdk.v2client import algod
from algosdk import encoding
from algosdk import transaction as txn
from algosdk.logic import get_application_address
from algosdk.encoding import decode_address

from pyteal import compileTeal, Mode
from crowdfunding_contract import approval_program, clear_program

def get_algod():
    algod_url = os.environ.get("ALGOD_URL", "https://testnet-api.algonode.cloud")
    algod_token = os.environ.get("ALGOD_TOKEN", "")
    algod_port = os.environ.get("ALGOD_PORT", "")
    if algod_port:
        full = f"{algod_url}:{algod_port}"
    else:
        full = algod_url
    headers = {"X-API-Key": algod_token} if algod_token else {}
    return algod.AlgodClient(algod_token, full, headers)

def compile_programs():
    # Compile PyTeal to TEAL v8+ (Algorand's current supports).
    approval_teal = compileTeal(approval_program(), Mode.Application, version=8)
    clear_teal = compileTeal(clear_program(), Mode.Application, version=8)
    algod_client = get_algod()
    approval_resp = algod_client.compile(approval_teal)
    clear_resp = algod_client.compile(clear_teal)
    approval_b = base64.b64decode(approval_resp["result"])
    clear_b = base64.b64decode(clear_resp["result"])
    return approval_b, clear_b

def _sp(algod_client: Optional[algod.AlgodClient] = None):
    algod_client = algod_client or get_algod()
    return algod_client.suggested_params()

def _encode(tx: txn.Transaction) -> str:
    # Base64 encoding of msgpack serialized txn
    return encoding.msgpack_encode(tx)

def _assign_gid(txs: List[txn.Transaction]) -> None:
    gid = txn.calculate_group_id(txs)
    for t in txs:
        t.group = gid

def build_create_app(admin_addr_b32: str, goal_microalgo: int, rate_per_1e6: int, deadline_round: int) -> Dict[str, Any]:
    algod_client = get_algod()
    approval, clear = compile_programs()
    sp = _sp(algod_client)
    on_complete = txn.OnComplete.NoOpOC.real
    # Global schema: (we use only a few ints & bytes, set wide allowance)
    global_schema = txn.StateSchema(num_uints=10, num_byte_slices=3)
    local_schema = txn.StateSchema(num_uints=1, num_byte_slices=0)
    app_args = [
        decode_address(admin_addr_b32),
        goal_microalgo.to_bytes(8, "big"),
        rate_per_1e6.to_bytes(8, "big"),
        deadline_round.to_bytes(8, "big"),
    ]
    # Sender will be filled by wallet at signing time; we leave it blank here and let frontend add 'from' or pass a hint.
    # For unsigned txns, we still need an address; we put a placeholder zero address and the wallet will rewrite it when signing.
    # Many wallets accept txns without 'from'; but py-algorand-sdk requires 'sender': put 0-address, wallets will override.
    zero = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAY5HFKQ=="
    sender = encoding.decode_address("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAY5HFKQ==")  # zero addr decoded
    create_txn = txn.ApplicationCreateTxn(
        sender="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAY5HFKQ==",  # 0-address as placeholder (base32)
        sp=sp,
        on_complete=txn.OnComplete.NoOpOC,
        approval_program=approval,
        clear_program=clear,
        global_schema=global_schema,
        local_schema=local_schema,
        app_args=app_args,
    )
    return {
        "txns": [_encode(create_txn)],
        "note": "ApplicationCreate (unsigned). Wallet should replace sender to connected account.",
    }

def build_setup_group(app_id: int, creator_addr_b32: str, asa_id: int, goal_microalgo: int, rate_per_1e6: int, deposit_microalgo: int, seed_amount_tokens: int) -> Dict[str, Any]:
    algod_client = get_algod()
    sp = _sp(algod_client)
    app_addr = get_application_address(app_id)

    pay_deposit = txn.PaymentTxn(
      sender=creator_addr_b32,
      sp=sp,
      receiver=app_addr,
      amt=deposit_microalgo,
    )

    appcall = txn.ApplicationNoOpTxn(
      sender=creator_addr_b32,
      sp=sp,
      index=app_id,
      app_args=[b"setup", asa_id.to_bytes(8, "big")],
      foreign_assets=[asa_id],
    )

    seed_asa = txn.AssetTransferTxn(
      sender=creator_addr_b32,
      sp=sp,
      index=asa_id,
      receiver=app_addr,
      amt=seed_amount_tokens,
    )

    txs = [pay_deposit, appcall, seed_asa]
    _assign_gid(txs)
    return {"txns": [_encode(t) for t in txs], "group": True}

def build_optin(app_id: int, addr_b32: str):
    algod_client = get_algod()
    sp = _sp(algod_client)
    # users opt-in locally to record LKEY_CONTRIB
    optin = txn.ApplicationOptInTxn(
        sender=addr_b32, sp=sp, index=app_id
    )
    return {"txns": [_encode(optin)]}

def build_contribute(app_id: int, investor_addr_b32: str, amount_microalgo: int):
    algod_client = get_algod()
    sp = _sp(algod_client)
    app_addr = get_application_address(app_id)

    appcall = txn.ApplicationNoOpTxn(
        sender=investor_addr_b32, sp=sp, index=app_id, app_args=[b"contribute"]
    )
    pay = txn.PaymentTxn(sender=investor_addr_b32, sp=sp, receiver=app_addr, amt=amount_microalgo)

    txs = [appcall, pay]
    _assign_gid(txs)
    return {"txns": [encoding.msgpack_encode(t) for t in txs], "group": True}

def build_claim(app_id: int, addr_b32: str, asa_id: int):
    algod_client = get_algod()
    sp = _sp(algod_client)
    call = txn.ApplicationNoOpTxn(
        sender=addr_b32, sp=sp, index=app_id, app_args=[b"claim"], foreign_assets=[asa_id]
    )
    return {"txns": [encoding.msgpack_encode(call)]}

def build_withdraw(app_id: int, creator_addr_b32: str):
    algod_client = get_algod()
    sp = _sp(algod_client)
    call = txn.ApplicationNoOpTxn(
        sender=creator_addr_b32, sp=sp, index=app_id, app_args=[b"withdraw"]
    )
    return {"txns": [encoding.msgpack_encode(call)]}

def build_refund(app_id: int, addr_b32: str):
    algod_client = get_algod()
    sp = _sp(algod_client)
    call = txn.ApplicationNoOpTxn(
        sender=addr_b32, sp=sp, index=app_id, app_args=[b"refund"]
    )
    return {"txns": [encoding.msgpack_encode(call)]}

def build_reclaim(app_id: int, creator_addr_b32: str):
    algod_client = get_algod()
    sp = _sp(algod_client)
    call = txn.ApplicationNoOpTxn(
        sender=creator_addr_b32, sp=sp, index=app_id, app_args=[b"reclaim"]
    )
    return {"txns": [encoding.msgpack_encode(call)]}

def build_sweep_success(app_id: int, creator_addr_b32: str):
    algod_client = get_algod()
    sp = _sp(algod_client)
    call = txn.ApplicationNoOpTxn(
        sender=creator_addr_b32, sp=sp, index=app_id, app_args=[b"sweep_asa_success"]
    )
    return {"txns": [encoding.msgpack_encode(call)]}

def build_sweep_failed(app_id: int, creator_addr_b32: str):
    algod_client = get_algod()
    sp = _sp(algod_client)
    call = txn.ApplicationNoOpTxn(
        sender=creator_addr_b32, sp=sp, index=app_id, app_args=[b"sweep_asa_failed"]
    )
    return {"txns": [encoding.msgpack_encode(call)]}

def build_close_vault(app_id: int, creator_addr_b32: str):
    algod_client = get_algod()
    sp = _sp(algod_client)
    call = txn.ApplicationNoOpTxn(
        sender=creator_addr_b32, sp=sp, index=app_id, app_args=[b"close_vault"]
    )
    return {"txns": [encoding.msgpack_encode(call)]}

def submit_signed(signed_group: List[str]) -> Dict[str, Any]:
    """Accept an array of base64-encoded signed transactions and broadcast."""
    algod_client = get_algod()
    stxs = [base64.b64decode(s) for s in signed_group]
    txid = algod_client.send_raw_transaction(stxs)
    return {"txid": txid}

def wait_for_confirmation(txid: str, timeout_rounds: int = 20) -> Dict[str, Any]:
    algod_client = get_algod()
    last = algod_client.status().get('last-round')
    current = last
    start = current
    while current < start + timeout_rounds:
        p = algod_client.pending_transaction_info(txid)
        if p.get('confirmed-round', 0) > 0:
            return p
        algod_client.status_after_block(current + 1)
        current += 1
    return {"status": "timeout", "last-round": current}
