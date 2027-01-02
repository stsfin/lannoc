/* Z9 Control Center — Zero-knowledge WebCrypto engine for the Password Manager.
 * Requires a Secure Context (HTTPS or localhost) so window.crypto.subtle is available.
 * Never sends master passwords, recovery keys, private keys, or plaintext secrets to the server. */
(() => {
  "use strict";

  const KDF_ITERS = 600000;
  const te = new TextEncoder();
  const td = new TextDecoder();

  const b64 = (buf) => {
    const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(s);
  };
  const unb64 = (str) => Uint8Array.from(atob(str), (c) => c.charCodeAt(0));
  const b64url = (buf) => b64(buf).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const unb64url = (str) => unb64(str.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((str.length + 3) % 4));
  const randBytes = (n) => crypto.getRandomValues(new Uint8Array(n));

  function isSecure() {
    return Boolean(window.isSecureContext && window.crypto && window.crypto.subtle);
  }

  async function deriveKek(passphrase, saltBytes, iterations = KDF_ITERS) {
    const base = await crypto.subtle.importKey("raw", te.encode(passphrase), "PBKDF2", false, ["deriveKey"]);
    return crypto.subtle.deriveKey(
      { name: "PBKDF2", salt: saltBytes, iterations, hash: "SHA-256" },
      base,
      { name: "AES-GCM", length: 256 },
      false,
      ["encrypt", "decrypt"]
    );
  }

  async function aesEncryptRaw(aesKey, plainBytes, aadStr = "") {
    const iv = randBytes(12);
    const params = aadStr ? { name: "AES-GCM", iv, additionalData: te.encode(aadStr) } : { name: "AES-GCM", iv };
    const ct = await crypto.subtle.encrypt(params, aesKey, plainBytes);
    return { ct: b64(ct), iv: b64(iv) };
  }

  async function aesDecryptRaw(aesKey, ctB64, ivB64, aadStr = "") {
    const iv = unb64(ivB64);
    const params = aadStr ? { name: "AES-GCM", iv, additionalData: te.encode(aadStr) } : { name: "AES-GCM", iv };
    const pt = await crypto.subtle.decrypt(params, aesKey, unb64(ctB64));
    return new Uint8Array(pt);
  }

  async function wrapWithPass(passphrase, rawBytes, iterations = KDF_ITERS) {
    const salt = randBytes(16);
    const kek = await deriveKek(passphrase, salt, iterations);
    const enc = await aesEncryptRaw(kek, rawBytes);
    return { ct: enc.ct, iv: enc.iv, salt: b64(salt) };
  }

  async function unwrapWithPass(passphrase, bundle, iterations = KDF_ITERS) {
    const kek = await deriveKek(passphrase, unb64(bundle.salt), iterations);
    return aesDecryptRaw(kek, bundle.ct, bundle.iv);
  }

  function makeRecoveryKey() {
    const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    const rnd = randBytes(32);
    let raw = "";
    for (let i = 0; i < 32; i++) raw += alphabet[rnd[i] % alphabet.length];
    return raw.match(/.{1,4}/g).join("-");
  }

  async function generateFolderKey() {
    return crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt", "decrypt"]);
  }

  async function importAesKey(rawBytes) {
    return crypto.subtle.importKey("raw", rawBytes, { name: "AES-GCM", length: 256 }, true, ["encrypt", "decrypt"]);
  }

  async function importPrivateKey(pkcs8Bytes) {
    return crypto.subtle.importKey("pkcs8", pkcs8Bytes, { name: "RSA-OAEP", hash: "SHA-256" }, true, ["decrypt"]);
  }

  async function generateMasterSetup(masterPassword) {
    const kp = await crypto.subtle.generateKey(
      { name: "RSA-OAEP", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
      true,
      ["encrypt", "decrypt"]
    );
    const publicKeyJwk = await crypto.subtle.exportKey("jwk", kp.publicKey);
    const privRaw = new Uint8Array(await crypto.subtle.exportKey("pkcs8", kp.privateKey));
    const personalKey = await generateFolderKey();
    const persRaw = new Uint8Array(await crypto.subtle.exportKey("raw", personalKey));
    const recoveryKey = makeRecoveryKey();
    const normRec = recoveryKey.replace(/-/g, "");

    const payload = {
      publicKeyJwk,
      encPrivateKey: await wrapWithPass(masterPassword, privRaw, KDF_ITERS),
      encPersonalKey: await wrapWithPass(masterPassword, persRaw, KDF_ITERS),
      recoveryEncPrivateKey: await wrapWithPass(normRec, privRaw, KDF_ITERS),
      recoveryEncPersonalKey: await wrapWithPass(normRec, persRaw, KDF_ITERS),
      kdfIterations: KDF_ITERS,
    };
    return { payload, recoveryKey, privateKey: kp.privateKey, personalKey, publicKeyJwk };
  }

  async function unlockWithPassword(status, masterPassword) {
    const iters = Number(status.kdfIterations) || KDF_ITERS;
    const privRaw = await unwrapWithPass(masterPassword, status.encPrivateKey, iters);
    const persRaw = await unwrapWithPass(masterPassword, status.encPersonalKey, iters);
    return {
      privateKey: await importPrivateKey(privRaw),
      personalKey: await importAesKey(persRaw),
      publicKeyJwk: status.publicKeyJwk,
    };
  }

  async function recoverWithKey(status, recoveryKeyInput, newMasterPassword) {
    const normRec = String(recoveryKeyInput || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
    const iters = Number(status.kdfIterations) || KDF_ITERS;
    const privRaw = await unwrapWithPass(normRec, status.recoveryEncPrivateKey, iters);
    const persRaw = await unwrapWithPass(normRec, status.recoveryEncPersonalKey, iters);
    const newRecoveryKey = makeRecoveryKey();
    const newNormRec = newRecoveryKey.replace(/-/g, "");
    const payload = {
      encPrivateKey: await wrapWithPass(newMasterPassword, privRaw, KDF_ITERS),
      encPersonalKey: await wrapWithPass(newMasterPassword, persRaw, KDF_ITERS),
      recoveryEncPrivateKey: await wrapWithPass(newNormRec, privRaw, KDF_ITERS),
      recoveryEncPersonalKey: await wrapWithPass(newNormRec, persRaw, KDF_ITERS),
      kdfIterations: KDF_ITERS,
    };
    return {
      payload,
      newRecoveryKey,
      privateKey: await importPrivateKey(privRaw),
      personalKey: await importAesKey(persRaw),
      publicKeyJwk: status.publicKeyJwk,
    };
  }

  async function wrapFolderKeyFor(folderKey, publicKeyJwk) {
    const pub = await crypto.subtle.importKey("jwk", publicKeyJwk, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
    const raw = await crypto.subtle.exportKey("raw", folderKey);
    const wrapped = await crypto.subtle.encrypt({ name: "RSA-OAEP" }, pub, raw);
    return b64(wrapped);
  }

  async function unwrapFolderKey(wrappedB64, privateKey) {
    const raw = await crypto.subtle.decrypt({ name: "RSA-OAEP" }, privateKey, unb64(wrappedB64));
    return importAesKey(new Uint8Array(raw));
  }

  async function encryptItem(folderKey, obj, aad = "") {
    const enc = await aesEncryptRaw(folderKey, te.encode(JSON.stringify(obj)), aad);
    return { ciphertext: enc.ct, iv: enc.iv };
  }

  async function decryptItem(folderKey, ciphertext, iv, aad = "") {
    const pt = await aesDecryptRaw(folderKey, ciphertext, iv, aad);
    return JSON.parse(td.decode(pt));
  }

  async function encryptOneTimeShare(obj) {
    const key = await generateFolderKey();
    const rawKey = new Uint8Array(await crypto.subtle.exportKey("raw", key));
    const enc = await aesEncryptRaw(key, te.encode(JSON.stringify(obj)));
    return { ciphertext: enc.ct, iv: enc.iv, fragmentKey: b64url(rawKey) };
  }

  async function decryptOneTimeShare(ciphertext, iv, fragmentKey) {
    const key = await importAesKey(unb64url(fragmentKey));
    const pt = await aesDecryptRaw(key, ciphertext, iv);
    return JSON.parse(td.decode(pt));
  }

  async function generateScriptKey() {
    const raw = randBytes(32);
    return { key: await importAesKey(raw), tokenKey: "z9pk_" + b64url(raw) };
  }

  async function wrapFolderKeyWithScriptKey(folderKey, scriptAesKey) {
    const rawFolder = new Uint8Array(await crypto.subtle.exportKey("raw", folderKey));
    return aesEncryptRaw(scriptAesKey, rawFolder);
  }

  function generatePassword({ length = 20, upper = true, lower = true, digits = true, symbols = true, noAmbiguous = true } = {}) {
    const clean = (s) => (noAmbiguous ? s.replace(/[Il1O0`'"\\]/g, "") : s);
    const pools = [];
    if (upper) pools.push(clean("ABCDEFGHIJKLMNOPQRSTUVWXYZ"));
    if (lower) pools.push(clean("abcdefghijklmnopqrstuvwxyz"));
    if (digits) pools.push(clean("0123456789"));
    if (symbols) pools.push(clean("!@#$%^&*()-_=+[]{}:;,.?"));
    if (!pools.length) pools.push("abcdefghijklmnopqrstuvwxyz0123456789");
    const all = pools.join("");
    const len = Math.max(8, Math.min(64, Number(length) || 20));
    const chars = [];
    const pick = (pool) => {
      const limit = Math.floor(256 / pool.length) * pool.length;
      let v;
      do { v = randBytes(1)[0]; } while (v >= limit);
      return pool[v % pool.length];
    };
    for (const p of pools) if (chars.length < len) chars.push(pick(p));
    while (chars.length < len) chars.push(pick(all));
    // Fisher-Yates shuffle with CSPRNG
    for (let i = chars.length - 1; i > 0; i--) {
      const j = randBytes(1)[0] % (i + 1);
      [chars[i], chars[j]] = [chars[j], chars[i]];
    }
    return chars.join("");
  }

  window.Z9PasswordsCrypto = {
    KDF_ITERS, isSecure, generateMasterSetup, unlockWithPassword, recoverWithKey,
    generateFolderKey, wrapFolderKeyFor, unwrapFolderKey,
    encryptItem, decryptItem, encryptOneTimeShare, decryptOneTimeShare, generateScriptKey, wrapFolderKeyWithScriptKey, generatePassword,
  };
})();
