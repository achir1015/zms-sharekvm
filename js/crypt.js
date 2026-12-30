/* 加密小工具（瀏覽器內建 WebCrypto）：群組金鑰導出、信封加密、固定碼、配對碼逐位驗證用的雜湊。 */
(function (global) {
  'use strict';
  const enc = new TextEncoder(), dec = new TextDecoder();
  const C = {};
  C.hex = (b) => Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, '0')).join('');
  C.unhex = (s) => new Uint8Array(s.match(/../g).map((x) => parseInt(x, 16)));
  C.rand = (n) => { const a = new Uint8Array(n); crypto.getRandomValues(a); return C.hex(a); };
  /** 0～max-1 的均勻亂數（避免取餘數造成某些數字比較常出現） */
  C.randInt = (max) => { const a = new Uint32Array(1), lim = Math.floor(2 ** 32 / max) * max; do crypto.getRandomValues(a); while (a[0] >= lim); return a[0] % max; };
  C.sha = async (s) => C.hex(await crypto.subtle.digest('SHA-256', enc.encode(s)));
  const b64 = (u8) => { let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); };
  const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

  const sealer = (key) => ({
    seal: async (o) => {
      const iv = crypto.getRandomValues(new Uint8Array(12));
      return { iv: b64(iv), ct: b64(new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, enc.encode(JSON.stringify(o))))) };
    },
    open: async (m) => {
      try { return JSON.parse(dec.decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: unb64(m.iv) }, key, unb64(m.ct)))); } catch (e) { return null; }   // 不是同一組的 → 當作沒收到
    },
  });
  /** 一次性金鑰交換（ECDH P-256）：還沒配對的兩台先建立臨時金鑰，伺服器就看不到裝置名稱與 IP。真假由之後的驗證碼把關。 */
  C.ecdh = async () => {
    const kp = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, false, ['deriveKey']);
    return {
      pub: b64(new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey))),
      with: async (pub) => sealer(await crypto.subtle.deriveKey({ name: 'ECDH', public: await crypto.subtle.importKey('raw', unb64(pub), { name: 'ECDH', namedCurve: 'P-256' }, false, []) }, kp.privateKey, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])),
    };
  };

  /** 群組金鑰 → 信封金鑰＋碰面地點代號（伺服器只看得到代號，推不回金鑰） */
  C.group = async (secret) => {
    const base = await crypto.subtle.importKey('raw', C.unhex(secret), 'HKDF', false, ['deriveBits', 'deriveKey']);
    const p = (info) => ({ name: 'HKDF', hash: 'SHA-256', salt: enc.encode('zms-sharekvm-1'), info: enc.encode(info) });
    const key = await crypto.subtle.deriveKey(p('envelope'), base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
    const hub = 'zkm-' + C.hex(await crypto.subtle.deriveBits(p('hub'), base, 128));
    return Object.assign({ hub }, sealer(key));
  };

  /** 固定碼 → 群組金鑰。固定碼可能被離線猜測，所以要求至少 12 個字並用 60 萬次運算拖慢猜測。 */
  C.fixed = async (code) => {
    const k = await crypto.subtle.importKey('raw', enc.encode(code.normalize('NFKC').trim()), 'PBKDF2', false, ['deriveBits']);
    return C.hex(await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', iterations: 600000, salt: enc.encode('zms-sharekvm-fixed-1') }, k, 256));
  };
  global.Crypt = C;
})(window);
