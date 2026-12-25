"""The SSH key vault and the script console: real ssh-keygen with throwaway keys, and a stand-in for ssh."""
import _paths  # noqa: F401
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_remote_console
import lannoc_ssh_keys
from lannoc_common import KeyedError


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_ssh_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def key_of(self, fn, *a, **k):
        with self.assertRaises(KeyedError) as cm:
            fn(*a, **k)
        return cm.exception.refusal()["error_key"]


@unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen is not installed")
class VaultTests(Case):
    def make(self, phrase=""):
        p = self.d / "outside"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", phrase, "-f", str(p)], check=True, stdin=subprocess.DEVNULL)
        text = p.read_text()
        pub = Path(f"{p}.pub").read_text().split()[1]
        p.unlink()
        Path(f"{p}.pub").unlink()
        return text, pub

    def test_import_works_out_the_public_half_and_delete_removes_the_files(self):
        text, pub = self.make()
        k = lannoc_ssh_keys.import_ssh_key(self.d, "Synthetic", text.replace("\n", "\r\n"), "ssh-ed25519 WRONG")
        self.assertEqual(k["publicKey"].split()[1], pub)
        self.assertTrue(k["fingerprint"].startswith("SHA256:"))
        listed = lannoc_ssh_keys.list_ssh_keys(self.d)
        self.assertEqual([x["id"] for x in listed], [k["id"]])
        self.assertNotIn("PRIVATE KEY", str(listed))
        self.assertEqual(lannoc_ssh_keys.delete_ssh_key(self.d, k["id"]), [])
        self.assertEqual([p.name for p in (self.d / "ssh_keys").iterdir()], ["index.json"])

    def test_a_key_that_ssh_could_not_use_is_refused_and_not_kept(self):
        text, _ = self.make("synthetic phrase")
        self.assertEqual(self.key_of(lannoc_ssh_keys.import_ssh_key, self.d, "Locked", text), "errSshKeyPass")
        junk = "-----BEGIN OPENSSH PRIVATE KEY-----\nbm90IGEga2V5\n-----END OPENSSH PRIVATE KEY-----"
        self.assertEqual(self.key_of(lannoc_ssh_keys.import_ssh_key, self.d, "Junk", junk), "errSshKeyBad")
        self.assertEqual(list((self.d / "ssh_keys").glob("*.key")), [])

    def test_a_mounted_file_is_listed_without_a_made_up_fingerprint_and_cannot_be_deleted_here(self):
        f = lannoc_ssh_keys._ssh_vault_dir(self.d) / "id_synthetic"
        f.write_text("not a key")
        self.assertEqual([(k["manual"], k["fingerprint"]) for k in lannoc_ssh_keys.list_ssh_keys(self.d)], [(True, "")])
        self.assertEqual(self.key_of(lannoc_ssh_keys.delete_ssh_key, self.d, "file:id_synthetic"), "errSshKeyMounted")
        self.assertTrue(f.exists())


class ConsoleTests(Case):
    def ssh(self, **kw):
        with mock.patch.object(lannoc_remote_console.shutil, "which", lambda n: n), mock.patch.object(lannoc_remote_console.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=3, stdout="Ärjy\r\n".encode(), stderr=b"why")
            try:
                return lannoc_remote_console.run_remote_script(self.d, **{"host": "192.0.2.4", "script": "uptime\necho ä", **kw}), run
            except KeyedError as exc:
                self.assertFalse(run.called)
                return exc.refusal()["error_key"], run

    def test_script_goes_out_as_written_and_the_answer_comes_back(self):
        res, run = self.ssh(user="CORP\\admin", port=2222)
        cmd, sent = run.call_args.args[0], run.call_args.kwargs["input"]
        self.assertIn("2222", cmd)
        self.assertTrue(any("CORP\\admin" in c for c in cmd))
        self.assertIn("echo ä".encode(), sent if sent else " ".join(cmd).encode())
        self.assertNotIn(b"\r\n", sent)
        self.assertEqual((res["ok"], res["exitCode"], res["stdout"], res["stderr"]), (False, 3, "Ärjy\n", "why"))

    def test_odd_names_and_a_missing_key_are_refused_not_guessed(self):
        self.assertEqual(self.ssh(host="srv one;x")[0], "errSshTarget")
        self.assertEqual(self.ssh(host="-oProxyCommand=x")[0], "errSshTarget")
        self.assertEqual(self.ssh(user="root evil")[0], "errSshTarget")
        self.assertEqual(self.ssh(key_id="k_gone")[0], "errSshKeyGone")

    def test_a_script_gets_as_long_as_a_playbook(self):
        import inspect
        import lannoc_ansible
        import lannoc_shutdown_seq
        self.assertEqual(inspect.signature(lannoc_ansible._run_subprocess_into_job).parameters["timeout"].default, lannoc_remote_console.SCRIPT_TIMEOUT_SEC)
        for ask, want in (({}, 180), ({"timeout": 999}, 999), ({"timeout": 9999}, 3600), ({"timeout": 5}, 5)):
            self.assertEqual(self.ssh(**ask)[1].call_args.kwargs["timeout"], want)
        with mock.patch.object(lannoc_remote_console, "run_remote_script", return_value={"ok": True}) as run:  # on battery the next host is waiting
            lannoc_shutdown_seq._run_step(self.d, "x", {"method": "ssh", "host": "192.0.2.4"})
        self.assertEqual(run.call_args.kwargs["timeout"], 25)

    def test_a_script_that_takes_too_long(self):
        with mock.patch.object(lannoc_remote_console.shutil, "which", lambda n: n), \
                mock.patch.object(lannoc_remote_console.subprocess, "run", side_effect=subprocess.TimeoutExpired(["ssh", "secret"], 3)):
            with self.assertRaises(KeyedError) as cm:
                lannoc_remote_console.run_remote_script(self.d, "192.0.2.4", "sleep 9", timeout=3)
        r = cm.exception.refusal()
        self.assertEqual((r["error_key"], r["error_params"]), ("errScriptTimeout", {"sec": 3}))
        self.assertNotIn("secret", r["error"])

    @unittest.skipUnless(shutil.which("powershell") or shutil.which("pwsh"), "PowerShell is not installed")
    def test_local_powershell_keeps_letters_and_has_clean_errors(self):
        r = lannoc_remote_console.run_remote_script(self.d, "", "Write-Progress x; Write-Output 'Ärjy-€'", mode="powershell_local", timeout=60)
        self.assertEqual((r["ok"], r["stdout"].strip(), r["stderr"].strip()), (True, "Ärjy-€", ""))

    @unittest.skipUnless(shutil.which("powershell") or shutil.which("pwsh"), "PowerShell is not installed")
    def test_local_powershell_scripts_of_any_length_and_their_exit_codes(self):
        def run(script):
            r = lannoc_remote_console.run_remote_script(self.d, "", script, mode="powershell_local", timeout=60)
            return r["exitCode"], r["stdout"].strip(), r["stderr"]
        self.assertEqual(run("# " + "x" * 40000 + "\nparam($x = 'Ä')\n\"$x\"")[:2], (0, "Ä"))
        self.assertEqual(run("'a'; exit 3")[:2], (3, "a"))
        self.assertEqual(run(f"& '{sys.executable}' -c 'raise SystemExit(5)'")[0], 5)
        self.assertEqual(run("begin { 'b' } process { } end { 'e' }")[:2], (0, "b\ne"))
        code, _, err = run("Get-Item syn-does-not-exist -ErrorAction Stop")
        self.assertEqual(code, 1)
        self.assertIn("syn-does-not-exist", err)
        self.assertNotIn("CLIXML", err)

    def test_shutdown_step_on_a_windows_server(self):
        import lannoc_shutdown_seq as seq
        no_bash = {"ok": False, "exitCode": 1, "stdout": "", "stderr": "'bash' is not recognized as an internal or external command"}
        for first, calls in ((no_bash, 2), ({**no_bash, "stderr": "shutdown: need to be root"}, 1)):
            with mock.patch.object(lannoc_remote_console, "run_remote_script", side_effect=[first, {"ok": True, "exitCode": 0, "stdout": "done", "stderr": ""}]) as run:
                ok, _ = seq._run_step(self.d, "syn", {"host": "192.0.2.4", "command": "shutdown /s"})
            self.assertEqual((ok, run.call_count), (calls == 2, calls))
        self.assertNotIn("mode", run.call_args.kwargs)

    def test_errors_from_windows_are_plain_text(self):
        raw = b'plain\n#< CLIXML\r\n<Objs Version="1.1.0.1"><Obj S="progress"/><S S="Error">Can\'t find &lt;x&gt;_x000D__x000A_</S><S S="Error">line 2</S></Objs>'
        self.assertEqual(lannoc_remote_console._powershell_errors(raw), b"plain\nCan't find <x>\r\nline 2")
        self.assertEqual(lannoc_remote_console._powershell_errors(b"why"), b"why")


if __name__ == "__main__":
    unittest.main()
