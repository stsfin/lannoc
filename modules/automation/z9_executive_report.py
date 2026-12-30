"""The executive report as a page to print (/api/v40/exec-report), with a summary by the AI when that is set up."""
from __future__ import annotations

import datetime
import html
from pathlib import Path
from typing import Any

from z9_asset_register import list_assets
from z9_common import Remembered
from z9_health_advisor import build_health_advisor
from z9_maintenance import list_maintenance_windows
from z9_page_text import html_lang

_AI_TEXT = Remembered(600)


def _ai_card(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path | None, lang: str = "en") -> str:
    """The AI summary, when the AI is set up and Settings has it in the reports. A model that does not answer leaves it out."""
    from z9_ai_reports import generate_ai_exec_summary
    from z9_local_ai import get_v51_ai_options
    from z9_page_text import fmt_text
    opts = get_v51_ai_options(saved)
    if data_dir is None or not (opts["aiConfigured"] and opts["includeInExecReports"]):
        return ""

    def ask() -> dict[str, Any]:
        r = generate_ai_exec_summary(saved, topology, data_dir)
        return {**r, "ok": not str(r["source"]).startswith("fallback")}
    states = [[n.get("id"), n.get("online")] for n in topology.get("nodes") or []]
    res = _AI_TEXT.get([opts["model"], lang, states], ask)
    if not res["ok"]:
        return ""
    ai_hdr = html.escape(fmt_text(lang, "repExecAiHdr", "AI summary"))
    ai_note = html.escape(fmt_text(lang, "repExecAiNote", "Written by {source}: check it before you pass it on.", source=res["source"]))
    return (f'<div class="card" style="margin-bottom:16px"><h2 style="margin:0 0 8px;font-size:16px">{ai_hdr}</h2>'
            f'<div style="white-space:pre-wrap;font-size:13px">{html.escape(res["narrative"])}</div>'
            f'<small style="color:var(--muted)">{ai_note}</small></div>')


def render_executive_report_html(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path | None = None, lang: str = "") -> str:
    from z9_page_text import fmt_text, resolve_report_lang
    eff_lang = resolve_report_lang(saved, lang=lang)
    t = lambda k, fb, **kw: html.escape(fmt_text(eff_lang, k, fb, **kw))
    nodes = (topology or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online"))
    adv = build_health_advisor(saved, topology)
    # Only windows running now, from the one maintenance store (modules/rmm/z9_maintenance.py).
    maint = [w for w in list_maintenance_windows(data_dir) if w.get("active")] if data_dir else []
    assets = list_assets(topology)
    now_s = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    f_rows = "".join(
        f'<tr><td><span class="p {html.escape(f["severity"])}">{html.escape(f["severity"].upper())}</span></td>'
        f'<td>{html.escape(f["category"])}</td><td><b>{html.escape(f["title"])}</b><br><small>{html.escape(f["detail"])}</small></td></tr>'
        for f in adv["findings"][:15]
    ) or f'<tr><td colspan="3">{t("repExecHealthy", "No open recommendations — network looks healthy!")}</td></tr>'
    return f"""<!doctype html>
<html {html_lang(eff_lang)}><head><meta charset="utf-8"><title>{t("repTitleExec", "Z9 Control Center Executive Summary Report")}</title>
<style>
  :root{{--bg:#0b1120;--panel:#111827;--surface:#0f172a;--border:#263248;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8}}
  html[data-theme="light"]{{--bg:#f8fafc;--panel:#ffffff;--surface:#f1f5f9;--border:#cbd5e1;--text:#0f172a;--muted:#64748b;--accent:#0284c7}}
  html[data-theme="slate"]{{--bg:#d9e0ea;--panel:#e6ebf2;--surface:#edf1f7;--border:#bcc7d8;--text:#0f172a;--muted:#475569;--accent:#0369a1}}
  html[data-theme="paper"]{{--bg:#e8e2d5;--panel:#f2ede2;--surface:#f7f3ea;--border:#cfc6b4;--text:#1f1b16;--muted:#5c5346;--accent:#0369a1}}
  body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);margin:0;padding:28px;line-height:1.45}}
  .wrap{{max-width:1080px;margin:0 auto}}
  .kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:18px 0}}
  .kpi{{border:1px solid var(--border);border-radius:12px;padding:14px 16px;background:var(--panel)}}
  .kpi .lbl{{font-size:12px;color:var(--muted);margin-bottom:4px}}
  .kpi .v{{font-size:24px;font-weight:800;color:var(--accent)}}
  .card{{border:1px solid var(--border);border-radius:12px;padding:16px;background:var(--panel)}}
  table{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:10px}}
  th,td{{border-bottom:1px solid var(--border);padding:8px 10px;text-align:left}}
  th{{background:var(--surface);color:var(--muted);font-weight:700}}
  .p{{font-size:10px;font-weight:700;padding:2px 7px;border-radius:99px}}
  .high{{background:rgba(239,68,68,.16);color:#f87171;border:1px solid rgba(239,68,68,.4)}}
  .warn{{background:rgba(245,158,11,.16);color:#fbbf24;border:1px solid rgba(245,158,11,.4)}}
  .info{{background:rgba(56,189,248,.16);color:#38bdf8;border:1px solid rgba(56,189,248,.4)}}
  .btn{{padding:7px 14px;font-size:13px;font-weight:600;cursor:pointer;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:#0b1120}}
  @media print{{:root{{--bg:#ffffff;--panel:#ffffff;--surface:#f1f5f9;--border:#cbd5e1;--text:#0f172a;--muted:#475569;--accent:#0284c7}}.np{{display:none}}body{{padding:12px}}}}
</style>
<script>
  try {{
    const th = localStorage.getItem("z9_theme_v1") || localStorage.getItem("theme");
    if (["light", "slate", "paper"].includes(th)) document.documentElement.setAttribute("data-theme", th);
    const custom = JSON.parse(localStorage.getItem("z9_custom_theme_v1") || "null");
    if (custom && typeof custom === "object") {{
      for (const [k, v] of Object.entries(custom)) if (v) document.documentElement.style.setProperty(k, v);
    }}
  }} catch (_) {{}}
</script></head><body>
  <div class="wrap">
    <div class="np" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <span style="font-size:12px;color:var(--muted)">Z9 Control Center</span>
      <button class="btn" onclick="window.print()">🖨 {t("repExecPrintBtn", "Print / Save as PDF")}</button>
    </div>
    <h1 style="margin:0">🗺️ {t("repTitleExec", "Z9 Control Center Executive Summary Report")}</h1>
    <div style="color:var(--muted);font-size:13px;margin-top:4px">{t("repGeneratedLbl", "Generated")} {now_s}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">{t("repExecKpiGrade", "Security & Health Grade")}</div><div class="v">{html.escape(adv['grade'])} ({adv['score']}/100)</div></div>
      <div class="kpi"><div class="lbl">{t("repExecKpiOnline", "Devices Online")}</div><div class="v">{online} / {len(nodes)}</div></div>
      <div class="kpi"><div class="lbl">{t("repExecKpiMaint", "Active Maintenance")}</div><div class="v">{len(maint)}</div></div>
      <div class="kpi"><div class="lbl">{t("repExecKpiAsset", "Tracked Asset Value")}</div><div class="v">{__import__("z9_currency").format_money(assets['totalCost'], __import__("z9_currency").get_server_currency(saved=saved), 0)}</div></div>
    </div>
    {_ai_card(saved, topology, data_dir, lang=eff_lang)}
    <div class="card">
      <h2 style="margin:0 0 8px;font-size:16px">{t("repExecRecsHdr", "Top Health & Security Recommendations")}</h2>
      <table><thead><tr><th>{t("repColSeverity", "Severity")}</th><th>{t("repColCategory", "Category")}</th><th>{t("repColFinding", "Finding")}</th></tr></thead><tbody>{f_rows}</tbody></table>
    </div>
  </div>
</body></html>"""


def _route_exec_report(req: Any) -> None:
    from z9_page_text import resolve_report_lang
    lang = resolve_report_lang(req.settings(), lang=str(req.query("lang") or ""), accept_language=str(req.headers.get("Accept-Language") or ""),
                               data_dir=req.data_dir, customer_id=str(req.query("customerId") or ""))
    html_bytes = render_executive_report_html(req.settings(), req.topology(), req.data_dir, lang=lang).encode("utf-8")
    req.send_bytes(200, "text/html; charset=utf-8", html_bytes)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v40/exec-report",        _route_exec_report,        None),
]
