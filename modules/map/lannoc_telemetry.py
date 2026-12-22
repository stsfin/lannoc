"""Old names of features that have modules of their own now (telemetry, WAN, backup, IPAM, capture, CA, app updates)."""
from __future__ import annotations

from lannoc_netflow_switch import (  # noqa: F401
    _parse_netflow_v5,
    _port_actions_file,
    _record_flow,
    execute_switch_port_action,
    get_netflow_matrix,
    ingest_netflow_sample,
    list_switch_port_actions,
    start_netflow_collector,
    stop_netflow_collector,
)
from lannoc_rack_env_power import (  # noqa: F401
    _evaluate_sensor_status,
    _rack_env_file,
    analyze_rack_redundancy,
    delete_rack_env_sensor,
    get_rack_env_sensors,
    poll_rack_env_sensors,
    save_rack_env_sensor,
)
from lannoc_isp_multiwan import (  # noqa: F401
    DEFAULT_MULTI_WAN,
    _DEFAULT_ISP_SLA,
    _isp_sla_file,
    _now_iso_wan,
    _tcp_probe_once,
    build_isp_evidence_pack_csv,
    build_isp_evidence_pack_html,
    capture_isp_evidence_probe,
    get_isp_sla_config,
    get_multi_wan_config,
    probe_multi_wan,
    save_isp_sla_config,
    save_multi_wan_config,
)
from lannoc_cloud_backup import (  # noqa: F401
    _DEFAULT_CLOUD_BACKUP,
    _cloud_backup_file,
    _cloud_sched_started,
    _record_backup_run,
    _refresh_gdrive_token,
    build_backup_bundle_zip,
    get_cloud_backup_config,
    run_gdrive_backup,
    run_truenas_backup,
    save_cloud_backup_config,
    start_cloud_backup_scheduler,
)
from lannoc_demo_replay import (  # noqa: F401
    _make_demo_floorplan_svg,
    build_enterprise_demo_topology,
    generate_replay_clip_svg,
)
from lannoc_wan_speedtest import (  # noqa: F401
    get_bufferbloat_history,
    record_bufferbloat_sample,
)
from lannoc_wan_trace import (  # noqa: F401
    _classify_hop,
    get_last_wan_traceroute,
    run_wan_traceroute,
)
from lannoc_packet_capture import (  # noqa: F401
    list_pcap_captures,
    start_pcap_capture,
)
from lannoc_private_ca import (  # noqa: F401
    get_private_ca_status,
    init_private_ca,
    issue_internal_cert,
    revoke_internal_cert,
)
from lannoc_ipam_tools import (  # noqa: F401
    calculate_subnet_cidr,
    export_dns_zone,
    find_stale_reserved_ips,
)
from lannoc_app_patching import (  # noqa: F401
    DEFAULT_THIRD_PARTY_APPS,
    _DOW,
    _app_patch_last_window,
    evaluate_due_app_patching,
    get_app_patching_policy,
    run_app_patching_dry_or_live,
    save_app_patching_policy,
)
