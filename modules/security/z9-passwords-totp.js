/* Z9 Control Center — Password manager: the one-time codes of an entry, from its authenticator key (RFC 6238). The key is a text of base32, or the
 * otpauth:// address of a QR code. */
(() => {
  "use strict";

  const ABC = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

  // null when it is no such key.
  function read(text) {
    let raw = String(text || "").trim(), digits = 6, period = 30, hash = "SHA-1";
    if (/^otpauth:/i.test(raw)) {
      let q;
      try { q = new URL(raw).searchParams; } catch (_) { return null; }
      raw = q.get("secret") || "";
      digits = Number(q.get("digits")) || 6;
      period = Number(q.get("period")) || 30;
      hash = { SHA256: "SHA-256", SHA512: "SHA-512" }[(q.get("algorithm") || "").toUpperCase()] || "SHA-1";
    }
    raw = raw.toUpperCase().replace(/[\s-]|=+$/g, "");
    if (raw.length < 8 || [...raw].some((c) => !ABC.includes(c)) || digits < 6 || digits > 8) return null;
    const bits = [...raw].map((c) => ABC.indexOf(c).toString(2).padStart(5, "0")).join("");
    return { key: Uint8Array.from(bits.match(/.{8}/g), (b) => parseInt(b, 2)), digits, period, hash };
  }

  // { code, left }: the code now, and for how many seconds it still counts.
  async function now(text, at = Date.now()) {
    const k = read(text);
    if (!k) return null;
    const secs = Math.floor(at / 1000), count = new DataView(new ArrayBuffer(8));
    count.setUint32(0, Math.floor(secs / k.period / 2 ** 32));
    count.setUint32(4, Math.floor(secs / k.period) >>> 0);
    const key = await crypto.subtle.importKey("raw", k.key, { name: "HMAC", hash: k.hash }, false, ["sign"]);
    const mac = new DataView(await crypto.subtle.sign("HMAC", key, count.buffer));
    const from = mac.getUint8(mac.byteLength - 1) & 15;
    return { code: String((mac.getUint32(from) & 0x7fffffff) % 10 ** k.digits).padStart(k.digits, "0"), left: k.period - (secs % k.period) };
  }

  window.Z9PasswordsTotp = { read, now };
})();
