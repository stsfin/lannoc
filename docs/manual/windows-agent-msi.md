# MSI of the Windows agent

A package of the RMM agent for companies that hand out programs with Group Policy, Intune or Configuration Manager (SCCM). For one or a few computers, the command under *RMM → Deploy / Enroll Agent* is simpler.

## Where to get it

- The [latest release](https://github.com/stsfin/lannoc/releases/latest): `z9-agent-windows-x86_64.msi`, or `z9-agent-windows-aarch64.msi` for Windows on ARM. The checksums are in `z9-agent-SHA256SUMS.txt`.
- The enrollment token: *RMM → Deploy / Enroll Agent*. For many computers, take a token for mass deployment.

## Install it

```powershell
msiexec /i z9-agent-windows-x86_64.msi /qn SERVER=https://z9.example.com TOKEN=lnrmm_enr_...
```

| Property | What it does |
| --- | --- |
| `SERVER` | Address of the Z9 server. |
| `TOKEN` | Enrollment token. |
| `ALLOWEXEC=1` | Z9 may run commands on the computer, if the token allows it too. Without it the agent only reports. |
| `CERTSHA256` | SHA-256 of the server's certificate, when the server uses its own. |
| `FAILOVER` | Addresses of standby servers, separated by commas. |
| `REENROLL=1` | Enrolls a computer again that already has the agent, for example for another server. |

- **Intune**: add it as a *Line-of-business app* and put the properties into *Command-line arguments*.
- **Configuration Manager**: put the properties into the installation program of the deployment type.
- **Group Policy** can't pass properties. Put them into a transform (`.mst`) or run the command in a startup script.

Without `SERVER` and `TOKEN`, or with a token that the server refuses, nothing is installed.

## What it does today

- **Update**: install the newer MSI over the old one. The computer stays the same endpoint, also when the command line still has the old token. Agents also update themselves from the server.
- **Repair** (`msiexec /fa z9-agent-windows-x86_64.msi`) brings back missing files and the service.
- **Over the PowerShell installer**: the MSI takes over that installation and keeps the endpoint.
- **Removal** takes away the program, the service, its settings and the agent's data. An endpoint removed on the RMM page removes the package too.
- **Uninstall PIN**: if one is set in Z9, Windows only removes the package with it: `msiexec /x z9-agent-windows-x86_64.msi /qn UNINSTALLPIN=...`. Without the PIN, the removal under *Windows settings → Apps* fails with a general error message.

The token isn't in the log that `msiexec /l*v` writes.

## Not supported

- The package isn't signed. Windows can warn when somebody opens it by hand.
- After the MSI, don't use the PowerShell installer on the same computer. Windows would list the agent twice.

## Program files

- `modules/rmm/z9_rmm_enrollment.py`: How an endpoint proves itself: enrolment tokens, for one endpoint or many, and the sign-in of agents
- `modules/rmm/z9_rmm_agent_updates.py`: New versions of the agent itself: the latest release on GitHub, the rules for updating, and how the tray icon looks
