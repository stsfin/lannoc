"""Windows web terminal (cmd / PowerShell) for the RMM agent.

The server sends this relay to a Windows agent as a signed PowerShell command. It compiles a small C# class
(Add-Type, .NET Framework, so it works with every agent version), opens a Windows pseudo console (ConPTY,
Windows 10 1809 / Server 2019 and newer) running cmd.exe or powershell.exe, and talks to the same
/api/v56/rmm-agent/pty/agent-sync endpoint as the Linux/macOS relay: it posts the console output and
long-polls for keystrokes and window-size changes. Like the agent, it trusts the server through the
certificate pin in the agent's config.json (whole certificate or public key) when one is set.
"""

from __future__ import annotations

import base64
import gzip

WIN_PTY_CS = r"""
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Security;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Microsoft.Win32.SafeHandles;

public static class LanNocWinPty {
    [StructLayout(LayoutKind.Sequential)] struct COORD { public short X; public short Y; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct STARTUPINFO {
        public int cb; public string lpReserved; public string lpDesktop; public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2; public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }
    [StructLayout(LayoutKind.Sequential)] struct STARTUPINFOEX { public STARTUPINFO StartupInfo; public IntPtr lpAttributeList; }
    [StructLayout(LayoutKind.Sequential)] struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }

    [DllImport("kernel32.dll", SetLastError = true)] static extern int CreatePseudoConsole(COORD size, SafeFileHandle hInput, SafeFileHandle hOutput, uint dwFlags, out IntPtr phPC);
    [DllImport("kernel32.dll")] static extern int ResizePseudoConsole(IntPtr hPC, COORD size);
    [DllImport("kernel32.dll")] static extern void ClosePseudoConsole(IntPtr hPC);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool CreatePipe(out SafeFileHandle r, out SafeFileHandle w, IntPtr sa, int size);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool InitializeProcThreadAttributeList(IntPtr list, int count, int flags, ref IntPtr size);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool UpdateProcThreadAttribute(IntPtr list, uint flags, IntPtr attr, IntPtr val, IntPtr size, IntPtr prev, IntPtr retSize);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool CreateProcessW(string app, StringBuilder cmd, IntPtr pa, IntPtr ta, bool inherit, uint flags, IntPtr env, string cwd, ref STARTUPINFOEX si, out PROCESS_INFORMATION pi);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr h, uint ms);
    [DllImport("kernel32.dll")] static extern bool TerminateProcess(IntPtr h, uint code);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

    static string server, token, pin, sid;
    static IntPtr hPC = IntPtr.Zero;
    static FileStream toConsole;
    static readonly object outLock = new object();
    static readonly StringBuilder pending = new StringBuilder();
    static readonly AutoResetEvent outReady = new AutoResetEvent(false);
    static volatile bool stop = false;
    static readonly JavaScriptSerializer json = new JavaScriptSerializer();

    static int[] Tl(byte[] d, int i) {
        int n = d[i + 1], h = 2;
        if ((n & 0x80) != 0) { int k = n & 0x7f; n = 0; for (int j = 0; j < k; j++) n = (n << 8) | d[i + 2 + j]; h = 2 + k; }
        return new int[] { i + h, i + h + n };
    }
    static string Hex(byte[] b) { StringBuilder s = new StringBuilder(); foreach (byte x in b) s.Append(x.ToString("x2")); return s.ToString(); }
    // Pin = SHA-256 of the whole certificate, or of its SubjectPublicKeyInfo (survives a renewed self-signed certificate).
    static bool PinOk(byte[] d) {
        using (SHA256 sha = SHA256.Create()) {
            if (Hex(sha.ComputeHash(d)) == pin) return true;
            try {
                int s = Tl(d, Tl(d, 0)[0])[0];
                if (d[s] == 0xA0) s = Tl(d, s)[1];
                for (int i = 0; i < 5; i++) s = Tl(d, s)[1];
                int e = Tl(d, s)[1];
                byte[] spki = new byte[e - s]; Array.Copy(d, s, spki, 0, e - s);
                return Hex(sha.ComputeHash(spki)) == pin;
            } catch { return false; }
        }
    }

    static Dictionary<string, object> Post(Dictionary<string, object> body, int timeoutMs) {
        body["session_id"] = sid;
        HttpWebRequest rq = (HttpWebRequest)WebRequest.Create(server + "/api/v56/rmm-agent/pty/agent-sync");
        rq.Method = "POST"; rq.ContentType = "application/json"; rq.Timeout = timeoutMs; rq.ReadWriteTimeout = timeoutMs;
        rq.Headers["Authorization"] = "Bearer " + token;
        rq.KeepAlive = true;
        if (pin.Length == 64) rq.ServerCertificateValidationCallback = delegate (object o, X509Certificate c, X509Chain ch, SslPolicyErrors e) { return c != null && PinOk(c.GetRawCertData()); };
        byte[] data = Encoding.UTF8.GetBytes(json.Serialize(body));
        using (Stream s = rq.GetRequestStream()) s.Write(data, 0, data.Length);
        using (HttpWebResponse r = (HttpWebResponse)rq.GetResponse())
        using (StreamReader sr = new StreamReader(r.GetResponseStream(), Encoding.UTF8)) {
            object o = json.DeserializeObject(sr.ReadToEnd());
            return (o as Dictionary<string, object>) ?? new Dictionary<string, object>();
        }
    }

    static void Handle(Dictionary<string, object> j) {
        object v;
        if (j.TryGetValue("stop", out v) && v is bool && (bool)v) { stop = true; outReady.Set(); }
        if (!j.TryGetValue("inputs", out v) || !(v is object[])) return;
        foreach (object inp in (object[])v) {
            try {
                Dictionary<string, object> d = inp as Dictionary<string, object>;
                if (d != null) {
                    object rz;
                    if (d.TryGetValue("resize", out rz) && rz is object[] && ((object[])rz).Length >= 2) {
                        object[] a = (object[])rz;
                        COORD c; c.Y = (short)Math.Max(5, Math.Min(200, Convert.ToInt32(a[0]))); c.X = (short)Math.Max(20, Math.Min(400, Convert.ToInt32(a[1])));
                        ResizePseudoConsole(hPC, c);
                    }
                } else if (inp != null) {
                    byte[] b = Encoding.UTF8.GetBytes(inp.ToString());
                    toConsole.Write(b, 0, b.Length); toConsole.Flush();
                }
            } catch { }
        }
    }

    public static void Run(string srv, string tok, string pinHex, string sessionId, string shell) {
        server = srv.TrimEnd('/'); token = tok; pin = (pinHex ?? "").Replace(":", "").ToLowerInvariant(); sid = sessionId;
        ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072;  // TLS 1.2
        ServicePointManager.DefaultConnectionLimit = 4;
        ServicePointManager.Expect100Continue = false;
        ServicePointManager.UseNagleAlgorithm = false;
        SafeFileHandle inRead, inWrite, outRead, outWrite;
        if (!CreatePipe(out inRead, out inWrite, IntPtr.Zero, 0) || !CreatePipe(out outRead, out outWrite, IntPtr.Zero, 0))
            throw new Exception("CreatePipe failed: " + Marshal.GetLastWin32Error());
        COORD size; size.X = 120; size.Y = 30;
        int hr = CreatePseudoConsole(size, inRead, outWrite, 0, out hPC);
        if (hr != 0) throw new Exception("CreatePseudoConsole failed (0x" + hr.ToString("x") + "): this needs Windows 10 1809 / Server 2019 or newer.");
        IntPtr attrSize = IntPtr.Zero;
        InitializeProcThreadAttributeList(IntPtr.Zero, 1, 0, ref attrSize);
        STARTUPINFOEX si = new STARTUPINFOEX();
        si.StartupInfo.cb = Marshal.SizeOf(typeof(STARTUPINFOEX));
        si.StartupInfo.dwFlags = 0x100;  // STARTF_USESTDHANDLES with no handles: the child must not inherit this process's redirected pipes
        si.lpAttributeList = Marshal.AllocHGlobal(attrSize);
        if (!InitializeProcThreadAttributeList(si.lpAttributeList, 1, 0, ref attrSize)) throw new Exception("InitializeProcThreadAttributeList failed");
        if (!UpdateProcThreadAttribute(si.lpAttributeList, 0, (IntPtr)0x00020016, hPC, (IntPtr)IntPtr.Size, IntPtr.Zero, IntPtr.Zero))
            throw new Exception("UpdateProcThreadAttribute failed: " + Marshal.GetLastWin32Error());
        string sysDir = Environment.SystemDirectory;
        string cmdLine = shell == "powershell"
            ? "\"" + sysDir + "\\WindowsPowerShell\\v1.0\\powershell.exe\" -NoLogo -NoProfile -ExecutionPolicy Bypass"
            : "\"" + sysDir + "\\cmd.exe\"";
        PROCESS_INFORMATION pi;
        string cwd = Environment.GetEnvironmentVariable("SystemDrive") + "\\";
        if (!CreateProcessW(null, new StringBuilder(cmdLine), IntPtr.Zero, IntPtr.Zero, false, 0x00080000 | 0x00000400, IntPtr.Zero, cwd, ref si, out pi))
            throw new Exception("CreateProcess failed: " + Marshal.GetLastWin32Error());
        inRead.Dispose(); outWrite.Dispose();  // the pseudo console holds its own copies
        toConsole = new FileStream(inWrite, FileAccess.Write);
        FileStream fromConsole = new FileStream(outRead, FileAccess.Read);

        Thread reader = new Thread(delegate () {
            Decoder dec = Encoding.UTF8.GetDecoder();
            byte[] buf = new byte[16384]; char[] cb = new char[16384 * 2];
            try {
                int n;
                while (!stop && (n = fromConsole.Read(buf, 0, buf.Length)) > 0) {
                    int c = dec.GetChars(buf, 0, n, cb, 0);
                    lock (outLock) pending.Append(cb, 0, c);
                    outReady.Set();
                }
            } catch { }
        });
        reader.IsBackground = true; reader.Start();

        Thread input = new Thread(delegate () {
            int fails = 0;
            while (!stop) {
                try { Dictionary<string, object> b = new Dictionary<string, object>(); b["wait"] = 20; Handle(Post(b, 40000)); fails = 0; }
                catch { if (++fails > 10) stop = true; Thread.Sleep(1000); }
            }
        });
        input.IsBackground = true; input.Start();

        DateTime hardEnd = DateTime.UtcNow.AddHours(12);
        int postFails = 0, outN = 0;
        try {
            while (!stop && DateTime.UtcNow < hardEnd) {
                outReady.WaitOne(25);
                bool exited = WaitForSingleObject(pi.hProcess, 0) == 0;
                if (exited) Thread.Sleep(150);  // let the last output arrive
                string outTxt;
                lock (outLock) {
                    int take = Math.Min(pending.Length, 60000);
                    outTxt = pending.ToString(0, take); pending.Remove(0, take);
                }
                if (outTxt.Length > 0 || exited) {
                    try {
                        Dictionary<string, object> b = new Dictionary<string, object>(); b["output"] = outTxt; b["exited"] = exited; b["out_n"] = ++outN;
                        Dictionary<string, object> answer;
                        try { answer = Post(b, 15000); }
                        catch (WebException) { answer = Post(b, 15000); }  // a kept connection can be closed; Z9 skips a piece it already has
                        Handle(answer); postFails = 0;
                    } catch { if (++postFails > 5) break; Thread.Sleep(500); }
                }
                if (exited) break;
            }
        } finally {
            stop = true;
            try { TerminateProcess(pi.hProcess, 0); } catch { }
            try { ClosePseudoConsole(hPC); } catch { }
            CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        }
    }
}
"""

# Runs in its own hidden powershell.exe, started by the signed command below. Errors go to a log the
# launcher reads back when the relay stops at once.
_WIN_PTY_PS = r"""
$ErrorActionPreference = 'Stop'
$log = Join-Path $env:ProgramData 'LAN-NOC-Agent\pty-relay.log'
try {
    $cfg = Get-Content -Raw -LiteralPath (Join-Path $env:ProgramData 'LAN-NOC-Agent\config.json') | ConvertFrom-Json
    $tok = if ($cfg.agent_token) { $cfg.agent_token } else { $cfg.token }
    $pin = ('' + $cfg.pin_sha256) -replace '[^0-9a-fA-F]', ''
    if (-not ('LanNocWinPty' -as [type])) {
        Add-Type -TypeDefinition $env:LANNOC_PTY_CS -ReferencedAssemblies System.Web.Extensions
    }
    [LanNocWinPty]::Run([string]$cfg.server, [string]$tok, [string]$pin, '__SID__', '__SHELL__')
} catch {
    ('{0:u} {1}' -f (Get-Date), $_.Exception.Message) | Out-File -LiteralPath $log -Append -Encoding utf8
    exit 1
}
"""


def _gz_b64(text: str) -> str:
    return base64.b64encode(gzip.compress(text.encode("utf-8"), 9)).decode("ascii")


def build_windows_pty_launcher(session_id: str, shell: str) -> str:
    """The signed PowerShell command for the agent: starts the relay in its own hidden process (so the
    agent's command returns at once) and reports the relay's error if it stops within a few seconds."""
    shell = "powershell" if shell == "powershell" else "cmd"
    relay = _WIN_PTY_PS.replace("__SID__", session_id).replace("__SHELL__", shell)
    # The child reads the C# source from an environment variable and the relay from a compressed literal:
    # this keeps its command line far below the 32 767-character limit.
    inner = (
        "$env:LANNOC_PTY_CS = (New-Object IO.StreamReader((New-Object IO.Compression.GZipStream((New-Object IO.MemoryStream(,"
        f"[Convert]::FromBase64String('{_gz_b64(WIN_PTY_CS)}'))), [IO.Compression.CompressionMode]::Decompress)))).ReadToEnd(); "
        "Invoke-Expression ((New-Object IO.StreamReader((New-Object IO.Compression.GZipStream((New-Object IO.MemoryStream(,"
        f"[Convert]::FromBase64String('{_gz_b64(relay)}'))), [IO.Compression.CompressionMode]::Decompress)))).ReadToEnd())"
    )
    enc = base64.b64encode(inner.encode("utf-16-le")).decode("ascii")
    return (
        "$log = Join-Path $env:ProgramData 'LAN-NOC-Agent\\pty-relay.log'\n"
        "$mark = if (Test-Path -LiteralPath $log) { (Get-Item -LiteralPath $log).Length } else { 0 }\n"
        # Started through WMI: the relay gets no handles of this command and is not in the agent's process tree,
        # so the agent's command ends at once and its time limit never stops the relay.
        "$ps = Join-Path $env:SystemRoot 'System32\\WindowsPowerShell\\v1.0\\powershell.exe'\n"
        f"$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{CommandLine = ('\"' + $ps + '\" -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -EncodedCommand {enc}')}}\n"
        "if ($r.ReturnValue -ne 0) { [Console]::Error.WriteLine('RELAY_EXITED: could not start the terminal relay (Win32_Process.Create ' + $r.ReturnValue + ')'); exit 1 }\n"
        "$rpid = $r.ProcessId\n"
        "Start-Sleep -Seconds 6\n"
        "if (-not (Get-Process -Id $rpid -ErrorAction SilentlyContinue)) {\n"
        "  $msg = ''\n"
        "  if (Test-Path -LiteralPath $log) { $fs = [IO.File]::ReadAllText($log); if ($fs.Length -gt $mark) { $msg = $fs.Substring([int]$mark).Trim() } }\n"
        "  [Console]::Error.WriteLine('RELAY_EXITED: the terminal relay stopped right after it started: ' + $msg)\n"
        "  exit 1\n"
        "}\n"
        f"Write-Output ('{shell} terminal relay running (pid ' + $rpid + ')')\n"
    )
