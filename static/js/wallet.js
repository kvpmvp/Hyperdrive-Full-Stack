/* Minimal Pera + Defly connect and sign helpers.
   Exposes:
   - connectUI()  -> opens provider choice dialog
   - getActiveAddress()
   - signAndSendGroup(base64Txns: string[]) -> returns array of base64(signed)
   - submitSigned(signed: string[]) -> POST to backend to broadcast
*/
let active = { provider: null, accounts: [], network: 'testnet' };
const pera = new window.PeraWalletConnect();
const defly = new window.DeflyConnect();

async function connectUI() {
  const choice = await providerPrompt();
  if (choice === 'pera') {
    try {
      active.accounts = await pera.connect();
      active.provider = 'pera';
    } catch (e) {
      console.error(e);
      alert('Pera connect failed');
    }
  } else if (choice === 'defly') {
    try {
      active.accounts = await defly.connect();
      active.provider = 'defly';
    } catch (e) {
      console.error(e);
      alert('Defly connect failed');
    }
  }
  const lbl = document.getElementById('walletLabel');
  lbl.textContent = active.accounts[0] ? short(active.accounts[0]) : '';
  const addrShort = document.getElementById('addrShort');
  if (addrShort) addrShort.textContent = active.accounts[0] ? short(active.accounts[0]) : '';
}

function getActiveAddress() {
  if (!active.accounts[0]) throw new Error('Connect wallet first');
  return active.accounts[0];
}

function short(addr){ return addr.slice(0,6)+'…'+addr.slice(-6); }

async function providerPrompt() {
  return new Promise((resolve) => {
    const modal = document.createElement('div');
    modal.className = 'fixed inset-0 bg-black/60 grid place-items-center z-50';
    modal.innerHTML = `
      <div class="bg-slate-900 border border-white/10 rounded-2xl p-6 w-[320px]">
        <h3 class="text-lg font-semibold mb-4">Connect wallet</h3>
        <div class="grid gap-2">
          <button id="pBtn" class="px-3 py-2 rounded-xl bg-white/10 hover:bg-white/20">Pera Wallet</button>
          <button id="dBtn" class="px-3 py-2 rounded-xl bg-white/10 hover:bg-white/20">Defly Wallet</button>
          <button id="cBtn" class="px-3 py-2 rounded-xl bg-white/10 hover:bg-white/20">Cancel</button>
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.querySelector('#pBtn').onclick = () => { modal.remove(); resolve('pera'); };
    modal.querySelector('#dBtn').onclick = () => { modal.remove(); resolve('defly'); };
    modal.querySelector('#cBtn').onclick = () => { modal.remove(); resolve(null); };
  });
}

function b64ToUint8(b64) {
  const binStr = atob(b64);
  const len = binStr.length;
  const bytes = new Uint8Array(len);
  for (let i=0;i<len;i++) bytes[i] = binStr.charCodeAt(i);
  return bytes;
}

async function signAndSendGroup(base64Txns) {
  if (!active.provider) throw new Error('Connect wallet first');
  const txnsToSign = base64Txns.map(b64 => ({ txn: b64ToUint8(b64) }));
  let signed;
  if (active.provider === 'pera') {
    signed = await pera.signTransaction([txnsToSign]);
    // pera returns nested array ([group][txn]); flatten and base64 encode
    return signed.flat().map(u8 => btoa(String.fromCharCode(...u8)));
  } else {
    const s = await defly.signTransaction([txnsToSign]);
    return s.flat().map(u8 => btoa(String.fromCharCode(...u8)));
  }
}

async function submitSigned(signed) {
  const r = await fetch('/api/submit', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({signed})});
  const j = await r.json();
  return j.txid;
}

// Hook connect button in layout
window.addEventListener('DOMContentLoaded', () => {
  const btn = document.getElementById('connectBtn');
  if (btn) btn.onclick = connectUI;
});
