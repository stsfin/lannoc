/* Z9 Control Center — The command that installs the agent, also for a server with a certificate of its own. */
(() => {
  "use strict";

  // Install one-liners for a server with a self-signed certificate: curl trusts exactly the pinned public key
  // (-k only skips the CA check, --pinnedpubkey is still enforced); Windows PowerShell 5.1 gets a callback that
  // accepts a certificate with an error only when its SHA-256 is the server's (sent encoded, so the same command
  // works pasted into cmd.exe or PowerShell).
  function pinnedInstallCmd(kind, url, pin) {
    const tls = pin && String(url).startsWith("https://") ? pin : null;
    if (kind === "windows") {
      const dl = `[Net.ServicePointManager]::SecurityProtocol=3072; irm -UseBasicParsing '${url}' | iex`;
      if (!tls || !tls.cert_sha256) return `powershell -NoProfile -ExecutionPolicy Bypass -Command "${dl}"`;
      const ps = `[Net.ServicePointManager]::ServerCertificateValidationCallback={param($s,$c,$h,$e) ($e -eq 'None') -or (([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($c.GetRawCertData())) -replace '-','') -eq '${String(tls.cert_sha256).toUpperCase()}')}; ${dl}`;
      let bin = "";
      for (let i = 0; i < ps.length; i++) { const c = ps.charCodeAt(i); bin += String.fromCharCode(c & 255, c >> 8); }
      return `powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand ${btoa(bin)}`;
    }
    const sh = { sh: "sudo sh", user: "bash" }[kind] || "sudo bash"; // user: for the own account, not for the computer
    const pinArg = tls && tls.spki_sha256_b64 ? `-k --pinnedpubkey 'sha256//${tls.spki_sha256_b64}' ` : "";
    return `curl -fsSL ${pinArg}'${url}' | ${sh}`;
  }
  window.LanMapPinnedInstallCmd = pinnedInstallCmd;
})();
