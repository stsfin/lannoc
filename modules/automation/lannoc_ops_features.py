"""Z9 Control Center Operations compatibility facade + config backup v39 bridge.

Split into dedicated single-feature modules:
- modules/integrations/lannoc_cloud_hybrid.py
- modules/core/lannoc_sso_totp.py
- modules/integrations/lannoc_mesh_actions.py
- modules/automation/lannoc_site_alerts.py
- modules/map/lannoc_ipam_lldp.py
- modules/map/lannoc_status_page.py
- modules/automation/lannoc_ops_advisor.py
"""
from __future__ import annotations

import base64
import calendar
import concurrent.futures
import csv
import datetime
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import pathlib
import platform
import re
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
import lannoc_config_backup as _cfgstore

from lannoc_cloud_hybrid import (  # noqa: F401
    _aws_ec2_query,
    _http_req,
    _iter_tag,
    _sigv4_sign,
    _ssl_ctx,
    _strip_ns,
    check_public_ip,
    fetch_aws_overview,
    fetch_cloudflare_overview,
    get_cloud_public_config,
    power_cycle_plug,
    save_cloud_config,
)
from lannoc_sso_totp import (  # noqa: F401
    _OIDC_STATES,
    _http_json,
    _totp_at,
    _totp_store,
    build_oidc_authorize_url,
    build_otpauth_uri,
    complete_oidc_callback,
    disable_user_totp,
    enable_user_totp,
    generate_totp_secret,
    get_oidc_public_config,
    get_user_totp_status,
    is_user_totp_enabled,
    save_oidc_config,
    setup_user_totp,
    verify_totp,
)
from lannoc_mesh_actions import (  # noqa: F401
    _UnixHTTPConnection,
    build_v35_digest_summary,
    fetch_vpn_mesh_peers,
    get_vpn_mesh_public_config,
    run_docker_quick_action,
    run_proxmox_quick_action,
    save_vpn_mesh_config,
)
from lannoc_site_alerts import (  # noqa: F401
    DEFAULT_ROUTING,
    _AGENTS_LOCK,
    _AGENTS_STATE,
    generate_agent_script,
    get_alert_routing_config,
    ingest_agent_report,
    is_in_quiet_hours,
    list_remote_agents,
    save_alert_routing_config,
    send_routed_alert,
)
from lannoc_ipam_lldp import (  # noqa: F401
    _PING_HISTORY,
    _configured_networks,
    _dhcp_pool,
    _node_ips,
    _probe_target,
    apply_discovered_links,
    build_ipam_pro_summary,
    build_network_change_feed,
    build_port_matrix,
    build_routing_tunnels_overview,
    discover_lldp_cdp_links,
    export_netbox_csv,
    import_netbox_csv,
    qr_svg,
    run_ping_matrix,
)
from lannoc_status_page import (  # noqa: F401
    fetch_uptime_kuma,
    get_status_page_config,
    save_status_page_config,
)
from lannoc_ops_advisor import (  # noqa: F401
    RISKY_PORTS,
    _SELF_HEAL_OFFLINE_SINCE,
    _udp_dns_a_query,
    add_maintenance_window,
    build_health_advisor,
    delete_maintenance_window,
    delete_self_heal_rule,
    due_self_heal_rules,
    execute_self_heal_rule,
    export_assets_csv,
    list_assets,
    list_maintenance_windows,
    list_self_heal_rules,
    plan_cidr_subnets,
    render_executive_report_html,
    run_split_dns_check,
    save_self_heal_rule,
    simulate_power_outage,
    update_node_asset,
)
from lannoc_config_backup import list_and_diff_configs, save_manual_config_snapshot
