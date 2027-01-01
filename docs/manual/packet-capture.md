# WAN traceroute and packet capture

**Tools → Visual WAN Traceroute & Live PCAP**.

## Traceroute

Runs from the server to a host name or an IP address, for up to 45 seconds. Each hop shows its address, the average delay, lost packets and where it is: LAN, CGNAT (the provider's shared range 100.64.0.0/10, or private addresses after the second hop on the way to a public address), provider, internet or target. A hop is marked when it and all the hops after it are 30 ms or more slower than the one before. One slow hop alone only means that this router is slow to answer the test.

If the target does not answer, the hops found so far are shown. The last good trace is in `v62_wan_trace.json`; a failed run does not replace it.

On Linux the server needs the `traceroute` program. Only an administrator can start a trace.

## Packet capture

Records traffic on an endpoint for 10 to 60 seconds, up to 10 MB, as a signed command to the agent. The list shows whether it is waiting, done or failed, with the size and the path of the file.

- It needs an administrator whose RMM role has the *Scripting* permission for that endpoint's customer, and your PIN or password, a passkey or single sign-on.
- **Linux and macOS** use `tcpdump`, which must be installed. The file is in `/tmp`, readable by the administrator only.
- **Windows** uses the built-in `pktmon`. The file is in `C:\ProgramData\LAN-NOC-Agent\captures`, open to SYSTEM and administrators only. Packet filters that were set in `pktmon` by hand are removed.
- The file stays on the endpoint until you delete it. **Inspect** in the list shows what is in it, and **Files** opens the endpoint's file manager there.
- An offline endpoint starts the capture when it comes back within 7 days.

Filters are written as for `tcpdump`, for example `tcp port 443`. On Windows a filter can use `tcp`, `udp`, `icmp`, `port` and `host`, joined with `and`, each once.

The captures are listed in `v62_pcap_captures.json` (the last 50).

## Inspecting a capture in the browser

- **Inspect** next to a finished capture reads its file straight from the endpoint. The endpoint must be online, and it can take up to a minute until it connects. Z9 asks for your PIN or password, a passkey or single sign-on, and the audit log shows that the file was read.
- **Open .pcap / .pcapng** at the bottom of the window reads a file from your own computer.

Both take classic `.pcap` and `.pcapng` files of up to 11 MB. The Z9 server reads the file, doesn't keep it, and shows:

- **HTTP** requests (`GET`, `POST`, etc., `Host` header, path) and responses
- **DNS** queries and answers (domain name, record type, response code)
- **TLS** `ClientHello` and `ServerHello` handshakes (TLS version and SNI server name)

No external tools (`tshark` / Wireshark) are required. A capture can be inspected once it has finished, not while it runs.

## Program files

- `modules/automation/z9_wan_trace.py`: Traceroute from the server to an address on the internet, with the hop where the delay jumps
- `modules/security/z9_packet_capture.py`: Packet capture on an endpoint: tcpdump on Linux and macOS, pktmon on Windows, for up to a minute
- `modules/security/z9_pcap_inspect.py`: Reads a capture file: web pages, DNS questions and TLS connections
