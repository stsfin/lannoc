"""Z9 Control Center MSP compatibility facade.

Split into dedicated single-feature modules:
- modules/core/lannoc_branding_psa.py
- modules/integrations/lannoc_probe_netbrain.py
- modules/core/lannoc_plugins_warroom.py
- modules/rmm/lannoc_msp_ops.py
- modules/core/lannoc_ha_reports.py
- modules/rmm/lannoc_msp_dashboard.py, lannoc_msp_billing.py, lannoc_msp_fleet_data.py
- modules/core/lannoc_omni_search.py, lannoc_home_view.py, lannoc_airgap_bundle.py
- modules/automation/lannoc_flow_integrations.py, lannoc_power_schedule.py
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import hmac
import html as _html
import importlib.util
import io
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import lannoc_config_backup as _cfgstore  # noqa: F401

def _resolve_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"



from lannoc_branding_psa import (  # noqa: F401
    BRANDING_MIME_MAP,
    BRANDING_SLOTS,
    EXT_MIME_MAP,
    ITGLUE_REGIONS,
    TICKETING_PROVIDERS,
    _branding_dir,
    _http_json,
    _itglue_links_path,
    _load_tickets,
    _sanitize_svg,
    _save_slot_logo,
    _save_tickets,
    _ticketing_auth_headers,
    _tickets_path,
    create_psa_ticket,
    get_branding_config,
    get_itglue_config,
    get_itglue_links,
    get_ticketing_config,
    list_psa_tickets,
    read_branding_logo,
    reset_branding_config,
    resolve_ticket,
    save_branding_config,
    save_itglue_config,
    save_ticketing_config,
    sync_itglue,
    test_itglue_connection,
    test_ticketing_connection,
)
from lannoc_probe_netbrain import (  # noqa: F401
    PROBE_STORE_FILE,
    _classify_device_local,
    _hash_token,
    _infer_host_category,
    _load_store,
    _norm_mac,
    _prune_enroll_tokens,
    _save_store,
    apply_netbrain_suggestion,
    authenticate_probe,
    create_enrollment_token,
    get_netbrain_config,
    import_probe_hosts,
    ingest_probe_report,
    list_probes,
    register_probe,
    revoke_probe,
    run_netbrain_analysis,
    save_netbrain_config,
    update_probe,
)
from lannoc_plugins_warroom import (  # noqa: F401
    _SAMPLE_PLUGIN_SRC,
    _default_warroom,
    _discover_plugin_files,
    _loaded_plugins,
    _now_iso,
    _plugin_lock,
    _plugin_modules,
    _plugins_dir,
    _plugins_state_file,
    _prune_expired_locks,
    _read_json,
    _remote_edge_file,
    _warroom_file,
    _wr_lock,
    _write_json,
    acquire_device_lock,
    check_device_lock_conflict,
    delete_remote_edge_peer,
    delete_warroom_note,
    get_remote_edge_peers,
    get_warroom_state,
    list_plugins,
    open_or_update_warroom,
    pin_warroom_note,
    release_device_lock,
    reload_plugins,
    run_plugin_action,
    save_remote_edge_peer,
    scaffold_sample_plugin,
    toggle_plugin,
)
from lannoc_msp_ops import (  # noqa: F401
    NETWORK_REPORTS,
    SCHEDULABLE_REPORTS,
    _EMAIL_RE,
    _PSA_PROVIDERS,
    _REPORT_TYPES,
    _SLA_HOURS,
    _SLUG_RE,
    _STATE_LOCK,
    _TICKET_PRIORITIES,
    _TICKET_STATUSES,
    _TOGGLEABLE_TABS,
    _baseline_of,
    _default_state,
    _hash_secret,
    _load_state,
    _migrate_msp_config_backups,
    _now_iso_utc,
    _push_psa_webhook,
    _save_state,
    _snap_out,
    _state_path,
    _verify_secret,
    accept_config_baseline,
    build_status_page_payload,
    correlate_root_cause,
    create_ticket,
    delete_status_page,
    delete_ticket,
    due_report_schedules,
    get_config_diff,
    get_report_schedule,
    handle_psa_inbound_webhook,
    list_config_backups,
    list_status_pages,
    list_tickets,
    mark_report_schedule_run,
    render_status_page_html,
    report_period_key,
    save_config_snapshot,
    save_psa_config,
    save_status_page,
    update_ticket,
)
from lannoc_ha_reports import (  # noqa: F401
    _OS_SUPPORT_END,
    _encryption_state,
    _in_scope,
    delete_report_schedule,
    generate_report,
    get_ha_config,
    get_ui_visibility,
    list_report_schedules,
    os_support_end,
    probe_ha_peers,
    save_ha_config,
    save_report_schedule,
    save_ui_visibility,
)
from lannoc_airgap_bundle import (  # noqa: F401
    export_airgap_audit_bundle,
    import_airgap_audit_bundle,
    list_imported_airgap_sites,
)
from lannoc_flow_integrations import get_integrations_status  # noqa: F401
from lannoc_home_view import get_home_view_config, save_home_view_config  # noqa: F401
from lannoc_msp_billing import (  # noqa: F401
    DEFAULT_BILLING_RATES,
    export_msp_billing_csv,
    get_msp_billing_rates,
    get_msp_billing_summary,
    save_msp_billing_rates,
)
from lannoc_msp_dashboard import get_msp_dashboard_summary  # noqa: F401
from lannoc_omni_search import SETTINGS_SEARCH_CATALOG, omni_search  # noqa: F401
from lannoc_power_schedule import (  # noqa: F401
    delete_green_energy_schedule,
    list_green_energy_schedules,
    run_green_energy_schedule,
    save_green_energy_schedule,
)
