window.TOPOLOGY_DATA = {
  "meta": {
    "name": "Demo LAN Topology",
    "subnet": "192.168.50.0/24",
    "gateway": "192.168.50.1",
    "scannedAt": "2026-01-01T12:00:00+00:00",
    "version": 76,
    "notes": "Sanitized demo topology (fictional household; MACs, IPs, names and identifiers are synthetic).",
    "floorplan": {
      "url": "",
      "opacity": 0.34,
      "scale": 1.25,
      "x": 280,
      "y": 20,
      "visible": false,
      "width": 986,
      "height": 1176
    }
  },
  "nodes": [
    {
      "id": "wan",
      "label": "ISP (WAN)",
      "category": "wan",
      "icon": "dna",
      "discovered": false,
      "confirmed": true,
      "online": true,
      "ips": [],
      "mac": null,
      "vendor": "Example ISP",
      "ports": [],
      "pingMs": null,
      "room": "",
      "notes": "",
      "x": 1240,
      "y": 50,
      "macs": [],
      "macIpMap": {}
    },
    {
      "id": "modem-isp",
      "label": "Cable Modem",
      "category": "modem",
      "discovered": false,
      "confirmed": true,
      "online": true,
      "ips": [],
      "mac": null,
      "vendor": "Example ISP Cable Modem",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 1240,
      "y": 150,
      "macs": [],
      "macIpMap": {}
    },
    {
      "id": "gw-1",
      "label": "ASUS GT-AX6000 (Router)",
      "category": "router",
      "icon": "asus",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.1"
      ],
      "mac": "08:BF:B8:7E:49:30",
      "vendor": "ASUS GT-AX6000",
      "ports": [
        22,
        53,
        80,
        8443
      ],
      "pingMs": 1.18,
      "room": "Living Room",
      "notes": "",
      "x": 1240,
      "y": 260,
      "macs": [
        "08:BF:B8:7E:49:30"
      ],
      "macIpMap": {
        "08:BF:B8:7E:49:30": [
          "192.168.50.1"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "08:BF:B8:7E:49:30",
        "found": true,
        "company": "ASUSTek COMPUTER INC.",
        "country": "TW",
        "address": "No.15,Lide Rd., Beitou, Dist.,Taipei 112,Taiwan, Taipei Taiwan 112, TW",
        "macPrefix": "08BFB8",
        "blockType": "MA-L",
        "blockStart": "08BFB8000000",
        "blockEnd": "08BFB8FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "sw-25g-router",
      "label": "Living Room Sw #2 (Router)",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "5×2.5G + 2×10G SFP+",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 1240,
      "y": 385,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 7
    },
    {
      "id": "sw-10g-core",
      "label": "Office 8-Port 10G SFP+",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "8× 10G SFP+ Switch",
      "ports": [],
      "pingMs": null,
      "room": "Office",
      "notes": "",
      "x": 440,
      "y": 520,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 8
    },
    {
      "id": "sw-pi-cluster",
      "label": "Lab 8-Port 2.5G Switch",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "8× 2.5G Switch",
      "ports": [],
      "pingMs": null,
      "room": "Office",
      "notes": "",
      "x": 80,
      "y": 800,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 10
    },
    {
      "id": "sw-pi-poe",
      "label": "Pi 4-Port PoE + 2×10G Sw",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "4× PoE + 2× 10G SFP+",
      "ports": [],
      "pingMs": null,
      "room": "Pi Cluster",
      "notes": "",
      "x": 140,
      "y": 930,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 6
    },
    {
      "id": "poe-rep-1",
      "label": "PoE Repeater #1",
      "category": "poe_injector",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "PoE Repeater",
      "ports": [],
      "pingMs": null,
      "room": "Pi Cluster",
      "notes": "",
      "x": 60,
      "y": 1055,
      "macs": [],
      "macIpMap": {}
    },
    {
      "id": "poe-rep-2",
      "label": "PoE Repeater #2",
      "category": "poe_injector",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "PoE Repeater",
      "ports": [],
      "pingMs": null,
      "room": "Pi Cluster",
      "notes": "",
      "x": 280,
      "y": 1055,
      "macs": [],
      "macIpMap": {}
    },
    {
      "id": "sw-25g-kids",
      "label": "Bedroom 2 5×2.5G+2×10G",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "5×2.5G + 2×10G SFP+",
      "ports": [],
      "pingMs": null,
      "room": "Bedroom 2",
      "notes": "",
      "x": 620,
      "y": 800,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 7
    },
    {
      "id": "sw-25g-livingroom",
      "label": "Living Room Sw #1 (TV)",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "5×2.5G + 2×10G SFP+",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 1000,
      "y": 520,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 7
    },
    {
      "id": "sw-25g-bedroom",
      "label": "Bedroom 1 2.5G Sw",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "2.5G Switch",
      "ports": [],
      "pingMs": null,
      "room": "Bedroom 1",
      "notes": "",
      "x": 1450,
      "y": 520,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 5
    },
    {
      "id": "poe-outdoor",
      "label": "PoE Injector (Outdoor)",
      "category": "poe_injector",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "PoE Injector",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 1760,
      "y": 520,
      "macs": [],
      "macIpMap": {}
    },
    {
      "id": "net-254",
      "label": "Outdoor TP-Link AP",
      "category": "ap",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.254"
      ],
      "mac": "40:ED:00:72:E2:07",
      "vendor": "TP-Link Systems (Outdoor AP)",
      "ports": [
        22,
        80,
        443
      ],
      "pingMs": 0.73,
      "room": "Outdoor",
      "notes": "",
      "x": 1760,
      "y": 660,
      "macs": [
        "40:ED:00:72:E2:07"
      ],
      "macIpMap": {
        "40:ED:00:72:E2:07": [
          "192.168.50.254"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "40:ED:00:72:E2:07",
        "found": true,
        "company": "TP-Link Systems Inc",
        "country": "HK",
        "address": "5 Peters Canyon Rd Suit 300, Irvine CA 92606, HK",
        "macPrefix": "40ED00",
        "blockType": "MA-L",
        "blockStart": "40ED00000000",
        "blockEnd": "40ED00FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "sw-25g-extra",
      "label": "Living Room Desk Sw",
      "category": "unmanaged_switch",
      "discovered": false,
      "confirmed": true,
      "ips": [],
      "mac": null,
      "vendor": "5×2.5G + 2×10G SFP+",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 2030,
      "y": 520,
      "macs": [],
      "macIpMap": {},
      "portCapacity": 7
    },
    {
      "id": "pc-10g-extra",
      "label": "Desktop PC (10GbE)",
      "category": "pc",
      "icon": "windows",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.234"
      ],
      "mac": "8C:A6:82:AA:BA:A5",
      "vendor": "XikeStor (10GbE NIC)",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 1940,
      "y": 660,
      "macs": [
        "8C:A6:82:AA:BA:A5"
      ],
      "macIpMap": {
        "8C:A6:82:AA:BA:A5": [
          "192.168.50.234"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": false,
      "macInfo": {
        "mac": "8C:A6:82:AA:BA:A5",
        "found": true,
        "company": "Anhui seeker electronic technology Co.,LTD",
        "country": "CN",
        "address": "No. 801 Shengli Road, Longzihu District, Bengbu City, Anhui Province, bengbu anhui 0, CN",
        "macPrefix": "8CA6827",
        "blockType": "MA-M",
        "blockStart": "8CA682700000",
        "blockEnd": "8CA6827FFFFF",
        "blockSize": 1048575,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pc-146",
      "label": "Laptop B (2.5G)",
      "category": "pc",
      "icon": "windows",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.112",
        "192.168.50.146"
      ],
      "mac": "80:6D:97:59:F5:A3 / 98:BD:80:09:A1:1E",
      "vendor": "2.5GbE (.112) + Intel Wi-Fi (.146)",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 2120,
      "y": 660,
      "macs": [
        "80:6D:97:59:F5:A3",
        "98:BD:80:09:A1:1E"
      ],
      "macIpMap": {
        "80:6D:97:59:F5:A3": [
          "192.168.50.112"
        ],
        "98:BD:80:09:A1:1E": [
          "192.168.50.146"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "80:6D:97:59:F5:A3",
        "found": true,
        "company": "Private",
        "country": "",
        "address": "",
        "macPrefix": "806D97",
        "blockType": "MA-L",
        "blockStart": "806D97000000",
        "blockEnd": "806D97FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": true,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "srv-nas",
      "label": "TrueNAS Server",
      "category": "server",
      "icon": "tux",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.2",
        "192.168.50.3",
        "192.168.50.26"
      ],
      "mac": "66:7F:3E:DF:BA:92",
      "vendor": "TrueNAS (10GbE)",
      "ports": [
        22,
        53,
        80,
        139,
        443,
        445,
        32400
      ],
      "pingMs": 0.54,
      "room": "Office",
      "notes": "",
      "x": 80,
      "y": 660,
      "macs": [
        "66:7F:3E:DF:BA:92"
      ],
      "macIpMap": {
        "66:7F:3E:DF:BA:92": [
          "192.168.50.2",
          "192.168.50.3",
          "192.168.50.26"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "66:7F:3E:DF:BA:92",
        "found": false,
        "company": "",
        "country": "",
        "address": "",
        "macPrefix": "",
        "blockType": "",
        "blockStart": "",
        "blockEnd": "",
        "blockSize": 0,
        "updated": "",
        "isRand": true,
        "isPrivate": false,
        "source": "local-rand",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "ha-115",
      "label": "Home Assistant (VM)",
      "category": "smarthome",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.115"
      ],
      "mac": "00:A0:98:ED:96:A9",
      "vendor": "TrueNAS VM (HAOS)",
      "ports": [
        8123
      ],
      "pingMs": 0.77,
      "room": "Office",
      "notes": "",
      "x": -280,
      "y": 660,
      "macs": [
        "00:A0:98:ED:96:A9"
      ],
      "macIpMap": {
        "00:A0:98:ED:96:A9": [
          "192.168.50.115"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "00:A0:98:ED:96:A9",
        "found": true,
        "company": "NetApp",
        "country": "US",
        "address": "1395 Crossman Ave, Sunnyvale, CA 94089, US",
        "macPrefix": "00A098",
        "blockType": "MA-L",
        "blockStart": "00A098000000",
        "blockEnd": "00A098FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "vm-55",
      "label": "WinServer2025 (VM)",
      "category": "server",
      "icon": "windows",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.55"
      ],
      "mac": "00:A0:98:02:BD:62",
      "vendor": "TrueNAS VM (Windows Server 2025)",
      "ports": [
        3389
      ],
      "pingMs": null,
      "room": "Office",
      "notes": "",
      "x": -280,
      "y": 770,
      "macs": [
        "00:A0:98:02:BD:62"
      ],
      "macIpMap": {
        "00:A0:98:02:BD:62": [
          "192.168.50.55"
        ]
      },
      "online": false,
      "macInfo": {
        "mac": "00:A0:98:02:BD:62",
        "found": true,
        "company": "NetApp",
        "country": "US",
        "address": "1395 Crossman Ave, Sunnyvale, CA 94089, US",
        "macPrefix": "00A098",
        "blockType": "MA-L",
        "blockStart": "00A098000000",
        "blockEnd": "00A098FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "vm-30",
      "label": "PXEBoot Server (VM)",
      "category": "server",
      "icon": "tux",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.30"
      ],
      "mac": "00:A0:98:03:C6:4F",
      "vendor": "TrueNAS VM (PXEBoot)",
      "ports": [
        22
      ],
      "pingMs": 0.63,
      "room": "Office",
      "notes": "",
      "x": -280,
      "y": 880,
      "macs": [
        "00:A0:98:03:C6:4F"
      ],
      "macIpMap": {
        "00:A0:98:03:C6:4F": [
          "192.168.50.30"
        ]
      },
      "online": true,
      "macInfo": {
        "mac": "00:A0:98:03:C6:4F",
        "found": true,
        "company": "NetApp",
        "country": "US",
        "address": "1395 Crossman Ave, Sunnyvale, CA 94089, US",
        "macPrefix": "00A098",
        "blockType": "MA-L",
        "blockStart": "00A098000000",
        "blockEnd": "00A098FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      },
      "lastSeen": "2026-01-01T12:00:00+00:00"
    },
    {
      "id": "pc-187",
      "label": "Workstation (This PC)",
      "category": "pc",
      "icon": "windows",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.187"
      ],
      "mac": "A0:AD:9F:FD:11:6A",
      "vendor": "ASUSTek (Marvell 10GbE)",
      "ports": [
        139,
        445
      ],
      "pingMs": 0,
      "room": "Office",
      "notes": "",
      "x": 260,
      "y": 660,
      "macs": [
        "A0:AD:9F:FD:11:6A"
      ],
      "macIpMap": {
        "A0:AD:9F:FD:11:6A": [
          "192.168.50.187"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": false,
      "macInfo": {
        "mac": "A0:AD:9F:FD:11:6A",
        "found": true,
        "company": "ASUSTek COMPUTER INC.",
        "country": "TW",
        "address": "15,Li-Te Rd., Peitou, Taipei 112, Taiwan, Taipei Taiwan 112, TW",
        "macPrefix": "A0AD9F",
        "blockType": "MA-L",
        "blockStart": "A0AD9F000000",
        "blockEnd": "A0AD9FFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "mesh-243",
      "label": "ASUS RT-AX88U (Office)",
      "category": "ap",
      "icon": "asus",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.243"
      ],
      "mac": "7C:10:C9:BD:95:3C",
      "vendor": "ASUS RT-AX88U",
      "ports": [
        22,
        80,
        8443
      ],
      "pingMs": 1.36,
      "room": "Office",
      "notes": "",
      "x": 440,
      "y": 660,
      "macs": [
        "7C:10:C9:BD:95:3C"
      ],
      "macIpMap": {
        "7C:10:C9:BD:95:3C": [
          "192.168.50.243"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "7C:10:C9:BD:95:3C",
        "found": true,
        "company": "ASUSTek COMPUTER INC.",
        "country": "TW",
        "address": "15,Li-Te Rd., Peitou, Taipei 112, Taiwan, Taipei Taiwan 112, TW",
        "macPrefix": "7C10C9",
        "blockType": "MA-L",
        "blockStart": "7C10C9000000",
        "blockEnd": "7C10C9FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "mesh-157",
      "label": "ASUS RT-AX59U (Kitchen)",
      "category": "ap",
      "icon": "asus",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.157"
      ],
      "mac": "08:BF:B8:9F:05:83",
      "vendor": "ASUS RT-AX59U",
      "ports": [
        22,
        80,
        8443
      ],
      "pingMs": 0.86,
      "room": "Kitchen",
      "notes": "",
      "x": 620,
      "y": 660,
      "macs": [
        "08:BF:B8:9F:05:83"
      ],
      "macIpMap": {
        "08:BF:B8:9F:05:83": [
          "192.168.50.157"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "08:BF:B8:9F:05:83",
        "found": true,
        "company": "ASUSTek COMPUTER INC.",
        "country": "TW",
        "address": "No.15,Lide Rd., Beitou, Dist.,Taipei 112,Taiwan, Taipei Taiwan 112, TW",
        "macPrefix": "08BFB8",
        "blockType": "MA-L",
        "blockStart": "08BFB8000000",
        "blockEnd": "08BFB8FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "mesh-195",
      "label": "ASUS RT-AX57 (Bedroom 2)",
      "category": "ap",
      "icon": "asus",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.195"
      ],
      "mac": "10:7C:61:E9:35:25",
      "vendor": "ASUS RT-AX57",
      "ports": [
        22,
        80,
        8443
      ],
      "pingMs": 0.81,
      "room": "Bedroom 2",
      "notes": "",
      "x": 640,
      "y": 930,
      "macs": [
        "10:7C:61:E9:35:25"
      ],
      "macIpMap": {
        "10:7C:61:E9:35:25": [
          "192.168.50.195"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "10:7C:61:E9:35:25",
        "found": true,
        "company": "ASUSTek COMPUTER INC.",
        "country": "TW",
        "address": "15,Li-Te Rd., Peitou, Taipei 112, Taiwan, Taipei Taiwan 112, TW",
        "macPrefix": "107C61",
        "blockType": "MA-L",
        "blockStart": "107C61000000",
        "blockEnd": "107C61FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "mesh-176",
      "label": "ASUS RP-AX58 (Bedroom)",
      "category": "ap",
      "icon": "asus",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.176"
      ],
      "mac": "10:7C:61:53:0D:98",
      "vendor": "ASUS RP-AX58",
      "ports": [
        22,
        80,
        8443
      ],
      "pingMs": 0.78,
      "room": "Bedroom 1",
      "notes": "",
      "x": 1540,
      "y": 660,
      "macs": [
        "10:7C:61:53:0D:98"
      ],
      "macIpMap": {
        "10:7C:61:53:0D:98": [
          "192.168.50.176"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "10:7C:61:53:0D:98",
        "found": true,
        "company": "ASUSTek COMPUTER INC.",
        "country": "TW",
        "address": "15,Li-Te Rd., Peitou, Taipei 112, Taiwan, Taipei Taiwan 112, TW",
        "macPrefix": "107C61",
        "blockType": "MA-L",
        "blockStart": "107C61000000",
        "blockEnd": "107C61FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "tv-134",
      "label": "Samsung QN85AA 75\" TV",
      "category": "media",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.134"
      ],
      "mac": "04:B9:E3:B8:A4:9E",
      "vendor": "Samsung QE75QN85AATXXH",
      "ports": [
        8080
      ],
      "pingMs": 0,
      "room": "Living Room",
      "notes": "",
      "x": 820,
      "y": 660,
      "macs": [
        "04:B9:E3:B8:A4:9E"
      ],
      "macIpMap": {
        "04:B9:E3:B8:A4:9E": [
          "192.168.50.134"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": false,
      "macInfo": {
        "mac": "04:B9:E3:B8:A4:9E",
        "found": true,
        "company": "Samsung Electronics Co.,Ltd",
        "country": "KR",
        "address": "129, Samsung-ro, Youngtongl-Gu, Suwon Gyeonggi-Do 16677, KR",
        "macPrefix": "04B9E3",
        "blockType": "MA-L",
        "blockStart": "04B9E3000000",
        "blockEnd": "04B9E3FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "game-190",
      "label": "PlayStation 5",
      "category": "media",
      "icon": "playstation",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.190"
      ],
      "mac": "00:E4:21:6E:AE:75",
      "vendor": "Sony PlayStation 5",
      "ports": [],
      "pingMs": 1.13,
      "room": "Living Room",
      "notes": "",
      "x": 1000,
      "y": 660,
      "macs": [
        "00:E4:21:6E:AE:75"
      ],
      "macIpMap": {
        "00:E4:21:6E:AE:75": [
          "192.168.50.190"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "00:E4:21:6E:AE:75",
        "found": true,
        "company": "Sony Interactive Entertainment Inc.",
        "country": "JP",
        "address": "1-7-1 Konan, Minato-ku Tokyo 108-0075, JP",
        "macPrefix": "00E421",
        "blockType": "MA-L",
        "blockStart": "00E421000000",
        "blockEnd": "00E421FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-174",
      "label": "IKEA Smart Hub",
      "category": "smarthome",
      "icon": "ikea",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.174"
      ],
      "mac": "68:EC:8A:A6:FE:4B",
      "vendor": "IKEA of Sweden",
      "ports": [
        8443
      ],
      "pingMs": 1.09,
      "room": "Living Room",
      "notes": "",
      "x": 1180,
      "y": 660,
      "macs": [
        "68:EC:8A:A6:FE:4B"
      ],
      "macIpMap": {
        "68:EC:8A:A6:FE:4B": [
          "192.168.50.174"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "68:EC:8A:A6:FE:4B",
        "found": true,
        "company": "IKEA of Sweden AB",
        "country": "SE",
        "address": "Box 72, Älmhult  343 81, SE",
        "macPrefix": "68EC8A",
        "blockType": "MA-L",
        "blockStart": "68EC8A000000",
        "blockEnd": "68EC8AFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "tv-126",
      "label": "Samsung 55\" TV (NU7400)",
      "category": "media",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.126"
      ],
      "mac": "70:2A:D5:D6:5A:F0",
      "vendor": "Samsung UE55NU7400",
      "ports": [
        8080
      ],
      "pingMs": 0,
      "room": "Bedroom 1",
      "notes": "",
      "x": 1360,
      "y": 660,
      "macs": [
        "70:2A:D5:D6:5A:F0"
      ],
      "macIpMap": {
        "70:2A:D5:D6:5A:F0": [
          "192.168.50.126"
        ]
      },
      "online": false,
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "macInfo": {
        "mac": "70:2A:D5:D6:5A:F0",
        "found": true,
        "company": "Samsung Electronics Co.,Ltd",
        "country": "KR",
        "address": "129, Samsung-ro, Youngtongl-Gu, Suwon Gyeonggi-Do 16677, KR",
        "macPrefix": "702AD5",
        "blockType": "MA-L",
        "blockStart": "702AD5000000",
        "blockEnd": "702AD5FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "media-23",
      "label": "HDHomeRun TV Tuner",
      "category": "media",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.23"
      ],
      "mac": "00:18:DD:54:7C:8B",
      "vendor": "Silicondust",
      "ports": [
        80,
        554
      ],
      "pingMs": 0.74,
      "room": "Bedroom 1",
      "notes": "",
      "x": 1360,
      "y": 790,
      "macs": [
        "00:18:DD:54:7C:8B"
      ],
      "macIpMap": {
        "00:18:DD:54:7C:8B": [
          "192.168.50.23"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "00:18:DD:54:7C:8B",
        "found": true,
        "company": "Silicondust Engineering Ltd",
        "country": "NZ",
        "address": "38 Lillington Road, Auckland, NZ",
        "macPrefix": "0018DD",
        "blockType": "MA-L",
        "blockStart": "0018DD000000",
        "blockEnd": "0018DDFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-162",
      "label": "Balcony Nest Cam",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.162"
      ],
      "mac": "18:B4:30:CE:6E:1C",
      "vendor": "Google Nest",
      "ports": [],
      "pingMs": 136.0,
      "room": "Balcony",
      "notes": "",
      "x": 1760,
      "y": 790,
      "macs": [
        "18:B4:30:CE:6E:1C"
      ],
      "macIpMap": {
        "18:B4:30:CE:6E:1C": [
          "192.168.50.162"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "18:B4:30:CE:6E:1C",
        "found": true,
        "company": "Nest Labs Inc.",
        "country": "US",
        "address": "3400 Hillview Ave., Palo Alto CA 94304, US",
        "macPrefix": "18B430",
        "blockType": "MA-L",
        "blockStart": "18B430000000",
        "blockEnd": "18B430FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-144",
      "label": "Bedroom Speaker",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.144"
      ],
      "mac": "F4:F5:D8:B8:AD:A8",
      "vendor": "Google Home / Cast",
      "ports": [
        8008,
        8443
      ],
      "pingMs": 2.43,
      "room": "Bedroom 1",
      "notes": "",
      "x": 1540,
      "y": 790,
      "macs": [
        "F4:F5:D8:B8:AD:A8"
      ],
      "macIpMap": {
        "F4:F5:D8:B8:AD:A8": [
          "192.168.50.144"
        ]
      },
      "online": true,
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "macInfo": {
        "mac": "F4:F5:D8:B8:AD:A8",
        "found": true,
        "company": "Google, Inc.",
        "country": "US",
        "address": "1600 Amphitheatre Parkway, Mountain View CA 94043, US",
        "macPrefix": "F4F5D8",
        "blockType": "MA-L",
        "blockStart": "F4F5D8000000",
        "blockEnd": "F4F5D8FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-252",
      "label": "Bedroom TV (Cast)",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.252"
      ],
      "mac": "1C:53:F9:3B:9B:60",
      "vendor": "Google Chromecast / TV",
      "ports": [
        8008,
        8443
      ],
      "pingMs": 69.9,
      "room": "Bedroom 1",
      "notes": "",
      "x": 1540,
      "y": 905,
      "macs": [
        "1C:53:F9:3B:9B:60"
      ],
      "macIpMap": {
        "1C:53:F9:3B:9B:60": [
          "192.168.50.252"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "1C:53:F9:3B:9B:60",
        "found": true,
        "company": "Google, Inc.",
        "country": "US",
        "address": "1600 Amphitheatre Parkway, Mountain View CA 94043, US",
        "macPrefix": "1C53F9",
        "blockType": "MA-L",
        "blockStart": "1C53F9000000",
        "blockEnd": "1C53F9FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-173",
      "label": "Office Speaker",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.173"
      ],
      "mac": "38:8B:59:66:69:9C",
      "vendor": "Google Home / Cast",
      "ports": [
        8008,
        8443
      ],
      "pingMs": 2.34,
      "room": "Office",
      "notes": "",
      "x": 440,
      "y": 800,
      "macs": [
        "38:8B:59:66:69:9C"
      ],
      "macIpMap": {
        "38:8B:59:66:69:9C": [
          "192.168.50.173"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "38:8B:59:66:69:9C",
        "found": true,
        "company": "Google, Inc.",
        "country": "US",
        "address": "1600 Amphitheatre Parkway, Mountain View CA 94043, US",
        "macPrefix": "388B59",
        "blockType": "MA-L",
        "blockStart": "388B59000000",
        "blockEnd": "388B59FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "tv-213",
      "label": "Samsung Soundbar Q995B",
      "category": "media",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.213"
      ],
      "mac": "D0:C2:4E:9A:F5:85",
      "vendor": "Samsung Q995B Soundbar",
      "ports": [
        8008,
        8080,
        8443
      ],
      "pingMs": 2.06,
      "room": "Living Room",
      "notes": "",
      "x": 1000,
      "y": 800,
      "macs": [
        "D0:C2:4E:9A:F5:85"
      ],
      "macIpMap": {
        "D0:C2:4E:9A:F5:85": [
          "192.168.50.213"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "D0:C2:4E:9A:F5:85",
        "found": true,
        "company": "Samsung Electronics Co.,Ltd",
        "country": "KR",
        "address": "129, Samsung-ro, Youngtongl-Gu, Suwon Gyeonggi-Do 16677, KR",
        "macPrefix": "D0C24E",
        "blockType": "MA-L",
        "blockStart": "D0C24E000000",
        "blockEnd": "D0C24EFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "tv-201",
      "label": "Odyssey OLED G8 34\"",
      "category": "media",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.201"
      ],
      "mac": "C8:12:0B:6D:9A:89",
      "vendor": "Samsung LS34BG850SUXEN",
      "ports": [
        8080
      ],
      "pingMs": 2.17,
      "room": "Office",
      "notes": "",
      "x": 1000,
      "y": 930,
      "macs": [
        "C8:12:0B:6D:9A:89"
      ],
      "macIpMap": {
        "C8:12:0B:6D:9A:89": [
          "192.168.50.201"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "C8:12:0B:6D:9A:89",
        "found": true,
        "company": "Samsung Electronics Co.,Ltd",
        "country": "KR",
        "address": "129, Samsung-ro, Youngtongl-Gu, Suwon Gyeonggi-Do 16677, KR",
        "macPrefix": "C8120B",
        "blockType": "MA-L",
        "blockStart": "C8120B000000",
        "blockEnd": "C8120BFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-192",
      "label": "Nest Home Hub",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.192"
      ],
      "mac": "1C:F2:9A:11:4A:19",
      "vendor": "Google Nest Hub",
      "ports": [
        8008,
        8443
      ],
      "pingMs": 4.23,
      "room": "Kitchen",
      "notes": "",
      "x": 820,
      "y": 790,
      "macs": [
        "1C:F2:9A:11:4A:19"
      ],
      "macIpMap": {
        "1C:F2:9A:11:4A:19": [
          "192.168.50.192"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "1C:F2:9A:11:4A:19",
        "found": true,
        "company": "Google, Inc.",
        "country": "US",
        "address": "1600 Amphitheatre Parkway, Mountain View CA 94043, US",
        "macPrefix": "1CF29A",
        "blockType": "MA-L",
        "blockStart": "1CF29A000000",
        "blockEnd": "1CF29AFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-191",
      "label": "Dishwasher (BSH)",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.191"
      ],
      "mac": "38:B4:D3:C3:95:17",
      "vendor": "BSH Hausgeräte (Home Connect)",
      "ports": [
        443
      ],
      "pingMs": 163,
      "room": "Kitchen",
      "notes": "",
      "x": 820,
      "y": 885,
      "macs": [
        "38:B4:D3:C3:95:17"
      ],
      "macIpMap": {
        "38:B4:D3:C3:95:17": [
          "192.168.50.191"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "38:B4:D3:C3:95:17",
        "found": true,
        "company": "BSH Hausgeräte GmbH",
        "country": "DE",
        "address": "Im Gewerbepark B10, Regensburg  93059, DE",
        "macPrefix": "38B4D3",
        "blockType": "MA-L",
        "blockStart": "38B4D3000000",
        "blockEnd": "38B4D3FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pi-100",
      "label": "LANCache Server (10GbE)",
      "category": "server",
      "icon": "tux",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.100"
      ],
      "mac": "1C:86:0B:D9:57:13",
      "vendor": "HP EliteDesk 800 G6 Mini",
      "ports": [
        22,
        53,
        80,
        443,
        9100
      ],
      "pingMs": 0.44,
      "room": "Office",
      "notes": "",
      "x": -100,
      "y": 930,
      "macs": [
        "1C:86:0B:D9:57:13"
      ],
      "macIpMap": {
        "1C:86:0B:D9:57:13": [
          "192.168.50.100"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "1C:86:0B:D9:57:13",
        "found": true,
        "company": "Guangdong Taiying Technology Co.,Ltd",
        "country": "CN",
        "address": "No 10. Wutai Road, Shutian, Humen Town, Dongguan Guangdong 523929, CN",
        "macPrefix": "1C860B",
        "blockType": "MA-L",
        "blockStart": "1C860B000000",
        "blockEnd": "1C860BFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pi-101",
      "label": "Pi Cluster .101",
      "category": "cluster",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.101"
      ],
      "mac": "DC:A6:32:1E:E7:3A",
      "vendor": "Raspberry Pi",
      "ports": [
        22,
        80,
        443,
        9100
      ],
      "pingMs": 0.66,
      "room": "Pi Cluster",
      "notes": "",
      "x": -140,
      "y": 1055,
      "macs": [
        "DC:A6:32:1E:E7:3A"
      ],
      "macIpMap": {
        "DC:A6:32:1E:E7:3A": [
          "192.168.50.101"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "DC:A6:32:1E:E7:3A",
        "found": true,
        "company": "Raspberry Pi Trading Ltd",
        "country": "GB",
        "address": "Maurice Wilkes Building, Cowley Road, Cambridge  CB4 0DS, GB",
        "macPrefix": "DCA632",
        "blockType": "MA-L",
        "blockStart": "DCA632000000",
        "blockEnd": "DCA632FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pi-102",
      "label": "Pi Cluster .102",
      "category": "cluster",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.102"
      ],
      "mac": "B8:27:EB:4C:4B:89",
      "vendor": "Raspberry Pi",
      "ports": [
        22,
        80,
        443,
        9100
      ],
      "pingMs": 0.14,
      "room": "Pi Cluster",
      "notes": "",
      "x": -140,
      "y": 1175,
      "macs": [
        "B8:27:EB:4C:4B:89"
      ],
      "macIpMap": {
        "B8:27:EB:4C:4B:89": [
          "192.168.50.102"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "B8:27:EB:4C:4B:89",
        "found": true,
        "company": "Raspberry Pi Foundation",
        "country": "US",
        "address": "Mitchell Wood House, Caldecote Cambridgeshire CB23 7NU, US",
        "macPrefix": "B827EB",
        "blockType": "MA-L",
        "blockStart": "B827EB000000",
        "blockEnd": "B827EBFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pi-103",
      "label": "Pi Cluster .103",
      "category": "cluster",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.103"
      ],
      "mac": "B8:27:EB:F8:1A:C6",
      "vendor": "Raspberry Pi",
      "ports": [
        22,
        80,
        443,
        9100
      ],
      "pingMs": 0.96,
      "room": "Pi Cluster",
      "notes": "",
      "x": 40,
      "y": 1175,
      "macs": [
        "B8:27:EB:F8:1A:C6"
      ],
      "macIpMap": {
        "B8:27:EB:F8:1A:C6": [
          "192.168.50.103"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "B8:27:EB:F8:1A:C6",
        "found": true,
        "company": "Raspberry Pi Foundation",
        "country": "US",
        "address": "Mitchell Wood House, Caldecote Cambridgeshire CB23 7NU, US",
        "macPrefix": "B827EB",
        "blockType": "MA-L",
        "blockStart": "B827EB000000",
        "blockEnd": "B827EBFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pi-104",
      "label": "Pi Cluster .104",
      "category": "cluster",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.104"
      ],
      "mac": "B8:27:EB:09:9A:5F",
      "vendor": "Raspberry Pi",
      "ports": [
        22,
        80,
        443,
        9100
      ],
      "pingMs": 0.96,
      "room": "Pi Cluster",
      "notes": "",
      "x": 220,
      "y": 1175,
      "macs": [
        "B8:27:EB:09:9A:5F"
      ],
      "macIpMap": {
        "B8:27:EB:09:9A:5F": [
          "192.168.50.104"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "B8:27:EB:09:9A:5F",
        "found": true,
        "company": "Raspberry Pi Foundation",
        "country": "US",
        "address": "Mitchell Wood House, Caldecote Cambridgeshire CB23 7NU, US",
        "macPrefix": "B827EB",
        "blockType": "MA-L",
        "blockStart": "B827EB000000",
        "blockEnd": "B827EBFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pi-105",
      "label": "Pi Cluster .105 / .159",
      "category": "cluster",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.105"
      ],
      "mac": "00:E0:4C:EF:7C:08",
      "vendor": "Realtek USB NIC",
      "ports": [
        22,
        9100
      ],
      "pingMs": 1.38,
      "room": "Pi Cluster",
      "notes": "",
      "x": 400,
      "y": 1175,
      "macs": [
        "00:E0:4C:EF:7C:08"
      ],
      "macIpMap": {
        "00:E0:4C:EF:7C:08": [
          "192.168.50.105"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "00:E0:4C:EF:7C:08",
        "found": true,
        "company": "REALTEK SEMICONDUCTOR CORP.",
        "country": "TW",
        "address": "1F, NO. 11, INDUSTRY E. RD. IX, HSINCHU 300, TW",
        "macPrefix": "00E04C",
        "blockType": "MA-L",
        "blockStart": "00E04C000000",
        "blockEnd": "00E04CFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-183",
      "label": "Prusa Core One (Gen2)",
      "category": "iot",
      "icon": "prusa",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.183"
      ],
      "mac": "CC:7B:5C:3E:07:45",
      "vendor": "Prusa Core One (PrusaLink)",
      "ports": [
        80
      ],
      "pingMs": 43,
      "room": "Office",
      "notes": "",
      "x": 40,
      "y": 1300,
      "macs": [
        "CC:7B:5C:3E:07:45"
      ],
      "macIpMap": {
        "CC:7B:5C:3E:07:45": [
          "192.168.50.183"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "CC:7B:5C:3E:07:45",
        "found": true,
        "company": "Espressif Inc.",
        "country": "VG",
        "address": "Vistra Corporate Services Centre, Wickhams Cay II, Road Town Tortola VG1110, VG",
        "macPrefix": "CC7B5C",
        "blockType": "MA-L",
        "blockStart": "CC7B5C000000",
        "blockEnd": "CC7B5CFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-206",
      "label": "Roborock Saros 10",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.206"
      ],
      "mac": "B0:4A:39:D9:0B:08",
      "vendor": "Roborock Saros 10",
      "ports": [],
      "pingMs": 202.0,
      "room": "Living Room",
      "notes": "",
      "x": 1180,
      "y": 930,
      "macs": [
        "B0:4A:39:D9:0B:08"
      ],
      "macIpMap": {
        "B0:4A:39:D9:0B:08": [
          "192.168.50.206"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "B0:4A:39:D9:0B:08",
        "found": true,
        "company": "Beijing Roborock Technology Co., Ltd.",
        "country": "CN",
        "address": "Floor 6,Building C,Kangjian Baosheng Plaza,No. 8 Heiquan Road,Haidian District, Beijing Beijing 100085, CN",
        "macPrefix": "B04A39",
        "blockType": "MA-L",
        "blockStart": "B04A39000000",
        "blockEnd": "B04A39FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "game-170",
      "label": "Nintendo Switch",
      "category": "media",
      "icon": "nintendo",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.170"
      ],
      "mac": "E0:F6:B5:C6:69:C0",
      "vendor": "Nintendo",
      "ports": [],
      "pingMs": null,
      "room": "Living Room",
      "notes": "",
      "x": 1340,
      "y": 1175,
      "macs": [
        "E0:F6:B5:C6:69:C0"
      ],
      "macIpMap": {
        "E0:F6:B5:C6:69:C0": [
          "192.168.50.170"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": false,
      "macInfo": {
        "mac": "E0:F6:B5:C6:69:C0",
        "found": true,
        "company": "Nintendo Co.,Ltd",
        "country": "JP",
        "address": "11-1 HOKOTATE-CHO KAMITOBA,MINAMI-KU, KYOTO KYOTO 601-8501, JP",
        "macPrefix": "E0F6B5",
        "blockType": "MA-L",
        "blockStart": "E0F6B5000000",
        "blockEnd": "E0F6B5FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "media-142",
      "label": "Android Phone (Xperia)",
      "category": "pc",
      "icon": "android",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.142"
      ],
      "mac": "3C:38:F4:66:43:32",
      "vendor": "Sony Xperia",
      "ports": [],
      "pingMs": 89,
      "room": "Mobile",
      "notes": "",
      "x": 1160,
      "y": 1175,
      "macs": [
        "3C:38:F4:66:43:32"
      ],
      "macIpMap": {
        "3C:38:F4:66:43:32": [
          "192.168.50.142"
        ]
      },
      "online": false,
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "macInfo": {
        "mac": "3C:38:F4:66:43:32",
        "found": true,
        "company": "Sony Corporation",
        "country": "JP",
        "address": "1-7-1 Konan Minato-ku, Tokyo  108-0075, JP",
        "macPrefix": "3C38F4",
        "blockType": "MA-L",
        "blockStart": "3C38F4000000",
        "blockEnd": "3C38F4FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-235",
      "label": "Dyson Air Purifier",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.235"
      ],
      "mac": "C8:FF:77:71:0B:D9",
      "vendor": "Dyson Limited",
      "ports": [],
      "pingMs": 20.2,
      "room": "Bedroom 2",
      "notes": "",
      "x": 640,
      "y": 1060,
      "macs": [
        "C8:FF:77:71:0B:D9"
      ],
      "macIpMap": {
        "C8:FF:77:71:0B:D9": [
          "192.168.50.235"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "C8:FF:77:71:0B:D9",
        "found": true,
        "company": "Dyson Limited",
        "country": "GB",
        "address": "Tetbury Hill, Malmesbury Wiltshire SN16 0RP, GB",
        "macPrefix": "C8FF77",
        "blockType": "MA-L",
        "blockStart": "C8FF77000000",
        "blockEnd": "C8FF77FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-248",
      "label": "Energy Price Lamp (WiZ)",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.248"
      ],
      "mac": "D8:A0:11:04:DF:56",
      "vendor": "WiZ (Signify)",
      "ports": [],
      "pingMs": 225.0,
      "room": "Living Room",
      "notes": "",
      "x": 800,
      "y": 1060,
      "macs": [
        "D8:A0:11:04:DF:56"
      ],
      "macIpMap": {
        "D8:A0:11:04:DF:56": [
          "192.168.50.248"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "D8:A0:11:04:DF:56",
        "found": true,
        "company": "WiZ",
        "country": "HK",
        "address": "Unit 1203-5, 12/F, Tower 1, Enterprise Square, 9 Sheung Yuet Road, Kowloon Bay Hong Kong 0000, HK",
        "macPrefix": "D8A011",
        "blockType": "MA-L",
        "blockStart": "D8A011000000",
        "blockEnd": "D8A011FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-221",
      "label": "Balcony Winter Lights",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.221"
      ],
      "mac": "A0:92:08:95:1D:B4",
      "vendor": "Tuya Smart",
      "ports": [],
      "pingMs": 115.0,
      "room": "Balcony",
      "notes": "",
      "x": 1760,
      "y": 1040,
      "macs": [
        "A0:92:08:95:1D:B4"
      ],
      "macIpMap": {
        "A0:92:08:95:1D:B4": [
          "192.168.50.221"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "A0:92:08:95:1D:B4",
        "found": true,
        "company": "Tuya Smart Inc.",
        "country": "US",
        "address": "160 Greentree Drive, Suite 101, Dover DE 19904, US",
        "macPrefix": "A09208",
        "blockType": "MA-L",
        "blockStart": "A09208000000",
        "blockEnd": "A09208FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-229",
      "label": "Nedis Zigbee Gateway",
      "category": "smarthome",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.229"
      ],
      "mac": "FC:67:1F:25:1A:1E",
      "vendor": "Nedis (Tuya Smart)",
      "ports": [],
      "pingMs": 15.2,
      "room": "Office",
      "notes": "",
      "x": 400,
      "y": 1300,
      "macs": [
        "FC:67:1F:25:1A:1E"
      ],
      "macIpMap": {
        "FC:67:1F:25:1A:1E": [
          "192.168.50.229"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "FC:67:1F:25:1A:1E",
        "found": true,
        "company": "Tuya Smart Inc.",
        "country": "US",
        "address": "160 Greentree Drive, Suite 101, Dover DE 19904, US",
        "macPrefix": "FC671F",
        "blockType": "MA-L",
        "blockStart": "FC671F000000",
        "blockEnd": "FC671FFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-249",
      "label": "Worldlight (Bedroom 1)",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.249"
      ],
      "mac": "D8:1F:12:13:A2:DB",
      "vendor": "Tuya Smart",
      "ports": [],
      "pingMs": 113.0,
      "room": "Bedroom 1",
      "notes": "",
      "x": 1540,
      "y": 1020,
      "macs": [
        "D8:1F:12:13:A2:DB"
      ],
      "macIpMap": {
        "D8:1F:12:13:A2:DB": [
          "192.168.50.249"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "D8:1F:12:13:A2:DB",
        "found": true,
        "company": "Tuya Smart Inc.",
        "country": "US",
        "address": "160 Greentree Drive, Suite 101, Dover DE 19904, US",
        "macPrefix": "D81F12",
        "blockType": "MA-L",
        "blockStart": "D81F12000000",
        "blockEnd": "D81F12FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-130",
      "label": "Nedis Zigbee Gateway (.130)",
      "category": "smarthome",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.130"
      ],
      "mac": "BC:DD:C2:BE:64:00",
      "vendor": "Nedis (Espressif / Tuya)",
      "ports": [
        6668
      ],
      "pingMs": 11,
      "room": "Office",
      "notes": "",
      "x": 760,
      "y": 1300,
      "macs": [
        "BC:DD:C2:BE:64:00"
      ],
      "macIpMap": {
        "BC:DD:C2:BE:64:00": [
          "192.168.50.130"
        ]
      },
      "online": false,
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "macInfo": {
        "mac": "BC:DD:C2:BE:64:00",
        "found": true,
        "company": "Espressif Inc.",
        "country": "VG",
        "address": "Vistra Corporate Services Centre, Wickhams Cay II, Road Town Tortola VG1110, VG",
        "macPrefix": "BCDDC2",
        "blockType": "MA-L",
        "blockStart": "BCDDC2000000",
        "blockEnd": "BCDDC2FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-169",
      "label": "Office Smart Plug",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.169"
      ],
      "mac": "80:7D:3A:29:21:CD",
      "vendor": "Espressif (Smart Plug)",
      "ports": [],
      "pingMs": 475.0,
      "room": "Office",
      "notes": "",
      "x": -140,
      "y": 1300,
      "macs": [
        "80:7D:3A:29:21:CD"
      ],
      "macIpMap": {
        "80:7D:3A:29:21:CD": [
          "192.168.50.169"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "80:7D:3A:29:21:CD",
        "found": true,
        "company": "Espressif Inc.",
        "country": "CN",
        "address": "Room 204, Building 2, 690 Bibo Rd, Pudong New Area, Shanghai Shanghai 201203, CN",
        "macPrefix": "807D3A",
        "blockType": "MA-L",
        "blockStart": "807D3A000000",
        "blockEnd": "807D3AFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-117",
      "label": "Prusa BuddyCam 3D",
      "category": "iot",
      "icon": "prusa",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.117"
      ],
      "mac": "88:49:2D:10:84:8D",
      "vendor": "Prusa Research (Buddy3D Camera)",
      "ports": [],
      "pingMs": 8,
      "room": "Office",
      "notes": "",
      "x": 220,
      "y": 1300,
      "macs": [
        "88:49:2D:10:84:8D"
      ],
      "macIpMap": {
        "88:49:2D:10:84:8D": [
          "192.168.50.117"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "88:49:2D:10:84:8D",
        "found": true,
        "company": "SHENZHEN BILIAN ELECTRONIC CO.，LTD",
        "country": "CN",
        "address": "Room 501, Building 3, No.32 Dafu Road, Zhangge Community, Fucheng Subdistrict, Longhua District,, Shenzhen City Guangdong Province 518000, CN",
        "macPrefix": "88492D",
        "blockType": "MA-L",
        "blockStart": "88492D000000",
        "blockEnd": "88492DFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-202",
      "label": "Toshiba AC Unit",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.202"
      ],
      "mac": "FC:DD:55:D2:FF:4B",
      "vendor": "Toshiba (WeWins Wi-Fi)",
      "ports": [],
      "pingMs": 424.0,
      "room": "Living Room",
      "notes": "",
      "x": 1160,
      "y": 1060,
      "macs": [
        "FC:DD:55:D2:FF:4B"
      ],
      "macIpMap": {
        "FC:DD:55:D2:FF:4B": [
          "192.168.50.202"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "FC:DD:55:D2:FF:4B",
        "found": true,
        "company": "Shenzhen WeWins wireless Co.,Ltd",
        "country": "CN",
        "address": "6/F.,B Wing,Yuehai Piaza,Nanhai Road, Shenzhen Guangdong 518000, CN",
        "macPrefix": "FCDD55",
        "blockType": "MA-L",
        "blockStart": "FCDD55000000",
        "blockEnd": "FCDD55FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-222",
      "label": "Living Room Nest Cam",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.222"
      ],
      "mac": "18:B4:30:0A:57:7D",
      "vendor": "Google Nest",
      "ports": [],
      "pingMs": 3.91,
      "room": "Living Room",
      "notes": "",
      "x": 1180,
      "y": 800,
      "macs": [
        "18:B4:30:0A:57:7D"
      ],
      "macIpMap": {
        "18:B4:30:0A:57:7D": [
          "192.168.50.222"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "18:B4:30:0A:57:7D",
        "found": true,
        "company": "Nest Labs Inc.",
        "country": "US",
        "address": "3400 Hillview Ave., Palo Alto CA 94304, US",
        "macPrefix": "18B430",
        "blockType": "MA-L",
        "blockStart": "18B430000000",
        "blockEnd": "18B430FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-240",
      "label": "Front Yard Nest Cam",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.240"
      ],
      "mac": "1C:53:F9:7A:E5:08",
      "vendor": "Google Nest",
      "ports": [],
      "pingMs": 311.0,
      "room": "Front Yard",
      "notes": "",
      "x": 800,
      "y": 1175,
      "macs": [
        "1C:53:F9:7A:E5:08"
      ],
      "macIpMap": {
        "1C:53:F9:7A:E5:08": [
          "192.168.50.240"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "1C:53:F9:7A:E5:08",
        "found": true,
        "company": "Google, Inc.",
        "country": "US",
        "address": "1600 Amphitheatre Parkway, Mountain View CA 94043, US",
        "macPrefix": "1C53F9",
        "blockType": "MA-L",
        "blockStart": "1C53F9000000",
        "blockEnd": "1C53F9FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "unk-172",
      "label": "Laptop A (10GbE)",
      "category": "pc",
      "icon": "windows",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.172",
        "192.168.50.145"
      ],
      "mac": "8C:A6:82:56:86:0F / 44:A3:BB:EC:04:BA",
      "vendor": "10GbE XikeStor (.172) + Intel Wi-Fi (.145)",
      "ports": [],
      "pingMs": null,
      "room": "Office",
      "notes": "",
      "x": 260,
      "y": 540,
      "macs": [
        "8C:A6:82:56:86:0F",
        "44:A3:BB:EC:04:BA"
      ],
      "macIpMap": {
        "8C:A6:82:56:86:0F": [
          "192.168.50.172"
        ],
        "44:A3:BB:EC:04:BA": [
          "192.168.50.145"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "8C:A6:82:56:86:0F",
        "found": true,
        "company": "Anhui seeker electronic technology Co.,LTD",
        "country": "CN",
        "address": "No. 801 Shengli Road, Longzihu District, Bengbu City, Anhui Province, bengbu anhui 0, CN",
        "macPrefix": "8CA6827",
        "blockType": "MA-M",
        "blockStart": "8CA682700000",
        "blockEnd": "8CA6827FFFFF",
        "blockSize": 1048575,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "unk-116",
      "label": "Samsung Fold 7",
      "category": "pc",
      "icon": "android",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.116"
      ],
      "mac": "16:C3:17:09:5A:5F",
      "vendor": "Samsung Galaxy Z Fold 7",
      "ports": [],
      "pingMs": 84,
      "room": "Mobile",
      "notes": "",
      "x": 980,
      "y": 1175,
      "macs": [
        "16:C3:17:09:5A:5F"
      ],
      "macIpMap": {
        "16:C3:17:09:5A:5F": [
          "192.168.50.116"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": false,
      "macInfo": {
        "mac": "16:C3:17:09:5A:5F",
        "found": false,
        "company": "",
        "country": "",
        "address": "",
        "macPrefix": "",
        "blockType": "",
        "blockStart": "",
        "blockEnd": "",
        "blockSize": 0,
        "updated": "",
        "isRand": true,
        "isPrivate": false,
        "source": "local-rand",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "mob-120",
      "label": "iPad",
      "category": "pc",
      "icon": "apple",
      "discovered": false,
      "confirmed": true,
      "ips": [
        "192.168.50.120"
      ],
      "mac": null,
      "vendor": "Apple iPad",
      "ports": [],
      "pingMs": null,
      "room": "Mobile",
      "notes": "",
      "x": 980,
      "y": 1060,
      "macs": [],
      "macIpMap": {},
      "online": false
    },
    {
      "id": "mob-188",
      "label": "iPhone",
      "category": "pc",
      "icon": "apple",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.188"
      ],
      "mac": "D2:20:34:54:19:EC",
      "vendor": "Apple iPhone",
      "ports": [],
      "pingMs": null,
      "room": "Mobile",
      "notes": "",
      "x": 1340,
      "y": 1060,
      "macs": [
        "D2:20:34:54:19:EC"
      ],
      "macIpMap": {
        "D2:20:34:54:19:EC": [
          "192.168.50.188"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": false,
      "macInfo": {
        "mac": "D2:20:34:54:19:EC",
        "found": false,
        "company": "",
        "country": "",
        "address": "",
        "macPrefix": "",
        "blockType": "",
        "blockStart": "",
        "blockEnd": "",
        "blockSize": 0,
        "updated": "",
        "isRand": true,
        "isPrivate": false,
        "source": "local-rand",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "unk-189",
      "label": "Govee Hexa Lights",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.189"
      ],
      "mac": "98:17:3C:27:C6:68",
      "vendor": "Govee",
      "ports": [],
      "pingMs": 2.3,
      "room": "Bedroom 2",
      "notes": "",
      "x": 640,
      "y": 1175,
      "macs": [
        "98:17:3C:27:C6:68"
      ],
      "macIpMap": {
        "98:17:3C:27:C6:68": [
          "192.168.50.189"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "98:17:3C:27:C6:68",
        "found": true,
        "company": "Private",
        "country": "",
        "address": "",
        "macPrefix": "98173C",
        "blockType": "MA-L",
        "blockStart": "98173C000000",
        "blockEnd": "98173CFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": true,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "unk-220",
      "label": "Gaming PC (10GbE)",
      "category": "pc",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.220"
      ],
      "mac": "88:C9:B3:2D:07:05",
      "vendor": "Custom PC (10GbE)",
      "ports": [],
      "pingMs": null,
      "room": "Bedroom 2",
      "notes": "",
      "x": 460,
      "y": 930,
      "macs": [
        "88:C9:B3:2D:07:05"
      ],
      "macIpMap": {
        "88:C9:B3:2D:07:05": [
          "192.168.50.220"
        ]
      },
      "online": false,
      "macInfo": {
        "mac": "88:C9:B3:2D:07:05",
        "found": true,
        "company": "Shenzhen MMUI Co.,Ltd",
        "country": "CN",
        "address": "Shenzhen MMUI Co.,Ltd, Shenzhen Guangdong 518000, CN",
        "macPrefix": "88C9B3B",
        "blockType": "MA-M",
        "blockStart": "88C9B3B00000",
        "blockEnd": "88C9B3BFFFFF",
        "blockSize": 1048575,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "unk-232",
      "label": "Nanoleaf Lighting",
      "category": "iot",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.232"
      ],
      "mac": "00:55:DA:C0:3C:21",
      "vendor": "Nanoleaf",
      "ports": [],
      "pingMs": 91.5,
      "room": "Office",
      "notes": "",
      "x": 940,
      "y": 1300,
      "macs": [
        "00:55:DA:C0:3C:21"
      ],
      "macIpMap": {
        "00:55:DA:C0:3C:21": [
          "192.168.50.232"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "00:55:DA:C0:3C:21",
        "found": true,
        "company": "Nanoleaf",
        "country": "CA",
        "address": "100 Front Street East, 4th Floor, Toronto Ontario M5A 1E1, CA",
        "macPrefix": "0055DA5",
        "blockType": "MA-M",
        "blockStart": "0055DA500000",
        "blockEnd": "0055DA5FFFFF",
        "blockSize": 1048575,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-141",
      "label": "Nest Protect (Hallway)",
      "category": "google",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.141"
      ],
      "mac": "18:B4:30:64:61:87",
      "vendor": "Google Nest Protect (Smoke Alarm)",
      "ports": [],
      "pingMs": null,
      "room": "Hallway",
      "notes": "",
      "x": 1940,
      "y": 1060,
      "macs": [
        "18:B4:30:64:61:87"
      ],
      "macIpMap": {
        "18:B4:30:64:61:87": [
          "192.168.50.141"
        ]
      },
      "online": false,
      "macInfo": {
        "mac": "18:B4:30:64:61:87",
        "found": true,
        "company": "Nest Labs Inc.",
        "country": "US",
        "address": "3400 Hillview Ave., Palo Alto CA 94304, US",
        "macPrefix": "18B430",
        "blockType": "MA-L",
        "blockStart": "18B430000000",
        "blockEnd": "18B430FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "apple-194",
      "label": "MacBook Air",
      "category": "pc",
      "icon": "apple",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.194"
      ],
      "mac": "2C:F0:EE:4C:31:E0",
      "vendor": "Apple MacBook Air",
      "ports": [],
      "pingMs": null,
      "room": "Office",
      "notes": "",
      "x": -320,
      "y": 1300,
      "macs": [
        "2C:F0:EE:4C:31:E0"
      ],
      "macIpMap": {
        "2C:F0:EE:4C:31:E0": [
          "192.168.50.194"
        ]
      },
      "online": true,
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "macInfo": {
        "mac": "2C:F0:EE:4C:31:E0",
        "found": true,
        "company": "Apple, Inc.",
        "country": "US",
        "address": "1 Infinite Loop, Cupertino CA 95014, US",
        "macPrefix": "2CF0EE",
        "blockType": "MA-L",
        "blockStart": "2CF0EE000000",
        "blockEnd": "2CF0EEFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "pc-198",
      "label": "Lenovo Laptop",
      "category": "pc",
      "icon": "windows",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.198"
      ],
      "mac": "18:26:49:0A:8A:C5",
      "vendor": "Lenovo (Intel Wi-Fi)",
      "ports": [],
      "pingMs": null,
      "room": "Office",
      "notes": "",
      "x": 580,
      "y": 1300,
      "macs": [
        "18:26:49:0A:8A:C5"
      ],
      "macIpMap": {
        "18:26:49:0A:8A:C5": [
          "192.168.50.198"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": false,
      "macInfo": {
        "mac": "18:26:49:0A:8A:C5",
        "found": true,
        "company": "Intel Corporate",
        "country": "MY",
        "address": "Lot 8, Jalan Hi-Tech 2/3, Kulim Kedah 09000, MY",
        "macPrefix": "182649",
        "blockType": "MA-L",
        "blockStart": "182649000000",
        "blockEnd": "182649FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "mob-212",
      "label": "OnePlus Nord",
      "category": "pc",
      "icon": "android",
      "discovered": true,
      "confirmed": true,
      "ips": [
        "192.168.50.212"
      ],
      "mac": "5E:6B:86:36:AB:35",
      "vendor": "OnePlus (Randomized MAC)",
      "ports": [],
      "pingMs": 180.0,
      "room": "Mobile",
      "notes": "",
      "x": 2120,
      "y": 1175,
      "macs": [
        "5E:6B:86:36:AB:35"
      ],
      "macIpMap": {
        "5E:6B:86:36:AB:35": [
          "192.168.50.212"
        ]
      },
      "lastSeen": "2026-01-01T12:00:00+00:00",
      "online": true,
      "macInfo": {
        "mac": "5E:6B:86:36:AB:35",
        "found": false,
        "company": "",
        "country": "",
        "address": "",
        "macPrefix": "",
        "blockType": "",
        "blockStart": "",
        "blockEnd": "",
        "blockSize": 0,
        "updated": "",
        "isRand": true,
        "isPrivate": false,
        "source": "local-rand",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "iot-230",
      "label": "Airthings Hub",
      "category": "smarthome",
      "discovered": false,
      "confirmed": true,
      "ips": [
        "192.168.50.230"
      ],
      "mac": "B4:10:7B:15:BC:1C",
      "macs": [
        "B4:10:7B:15:BC:1C"
      ],
      "macIpMap": {
        "B4:10:7B:15:BC:1C": [
          "192.168.50.230"
        ]
      },
      "vendor": "Airthings (Air Quality Hub)",
      "ports": [],
      "pingMs": null,
      "room": "Bedroom 1",
      "notes": "",
      "online": false,
      "x": 1360,
      "y": 930,
      "macInfo": {
        "mac": "B4:10:7B:15:BC:1C",
        "found": true,
        "company": "Texas Instruments",
        "country": "US",
        "address": "12500 TI Blvd, Dallas TX 75243, US",
        "macPrefix": "B4107B",
        "blockType": "MA-L",
        "blockStart": "B4107B000000",
        "blockEnd": "B4107BFFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    },
    {
      "id": "goog-156",
      "label": "Nest Protect (Kitchen)",
      "category": "google",
      "discovered": false,
      "confirmed": true,
      "ips": [
        "192.168.50.156"
      ],
      "mac": "18:B4:30:CB:D2:5F",
      "macs": [
        "18:B4:30:CB:D2:5F"
      ],
      "macIpMap": {
        "18:B4:30:CB:D2:5F": [
          "192.168.50.156"
        ]
      },
      "vendor": "Google Nest Protect (Smoke Alarm)",
      "ports": [],
      "pingMs": null,
      "room": "Kitchen",
      "notes": "",
      "online": false,
      "x": 820,
      "y": 980,
      "macInfo": {
        "mac": "18:B4:30:CB:D2:5F",
        "found": true,
        "company": "Nest Labs Inc.",
        "country": "US",
        "address": "3400 Hillview Ave., Palo Alto CA 94304, US",
        "macPrefix": "18B430",
        "blockType": "MA-L",
        "blockStart": "18B430000000",
        "blockEnd": "18B430FFFFFF",
        "blockSize": 16777215,
        "updated": "2020-01-01",
        "isRand": false,
        "isPrivate": false,
        "source": "maclookup.app",
        "fetchedAt": "2026-01-01T12:00:00+00:00"
      }
    }
  ],
  "links": [
    {
      "id": "l-wan",
      "from": "wan",
      "to": "modem-isp",
      "type": "wan",
      "label": "2G Coax",
      "confirmed": true
    },
    {
      "id": "l-modem-gw",
      "from": "modem-isp",
      "to": "gw-1",
      "type": "2.5gbe",
      "label": "2.5G WAN",
      "confirmed": true
    },
    {
      "id": "l-gw-swrouter",
      "from": "gw-1",
      "to": "sw-25g-router",
      "type": "2.5gbe",
      "label": "2.5G LAN",
      "confirmed": true
    },
    {
      "id": "l-swrouter-poe",
      "from": "sw-25g-router",
      "to": "poe-outdoor",
      "type": "ethernet",
      "label": "Data",
      "confirmed": true
    },
    {
      "id": "l-poe-tplink",
      "from": "poe-outdoor",
      "to": "net-254",
      "type": "poe",
      "label": "PoE",
      "confirmed": true
    },
    {
      "id": "l-tplink-nest",
      "from": "net-254",
      "to": "goog-162",
      "type": "wifi",
      "label": "Outdoor Wi-Fi",
      "confirmed": true
    },
    {
      "id": "l-swrouter-extra",
      "from": "sw-25g-router",
      "to": "sw-25g-extra",
      "type": "optical",
      "label": "10G Optical",
      "confirmed": true
    },
    {
      "id": "l-extra-pc10g",
      "from": "sw-25g-extra",
      "to": "pc-10g-extra",
      "type": "10gbe",
      "label": "10GbE",
      "confirmed": true
    },
    {
      "id": "l-extra-laptop",
      "from": "sw-25g-extra",
      "to": "pc-146",
      "type": "2.5gbe",
      "label": "2.5GbE",
      "confirmed": true
    },
    {
      "id": "l-extra-xike",
      "from": "sw-10g-core",
      "to": "unk-172",
      "type": "10gbe",
      "label": "10GbE",
      "confirmed": true
    },
    {
      "id": "l-living-bedroom",
      "from": "sw-25g-router",
      "to": "sw-25g-bedroom",
      "type": "2.5gbe",
      "label": "2.5GbE",
      "confirmed": true
    },
    {
      "id": "l-bed-tv",
      "from": "sw-25g-bedroom",
      "to": "tv-126",
      "type": "ethernet",
      "label": "Ethernet",
      "confirmed": true
    },
    {
      "id": "l-bed-mesh",
      "from": "sw-25g-bedroom",
      "to": "mesh-176",
      "type": "backhaul",
      "label": "AiMesh (RP-AX58)",
      "confirmed": true
    },
    {
      "id": "l-bed-hdhr",
      "from": "sw-25g-bedroom",
      "to": "media-23",
      "type": "ethernet",
      "label": "Ethernet",
      "confirmed": true
    },
    {
      "id": "l-bed-spk",
      "from": "mesh-176",
      "to": "goog-144",
      "type": "wifi",
      "label": "5G Wi-Fi",
      "confirmed": true
    },
    {
      "id": "l-bed-cast",
      "from": "mesh-176",
      "to": "goog-252",
      "type": "wifi",
      "label": "Wi-Fi",
      "confirmed": true
    },
    {
      "id": "l-swrouter-living",
      "from": "sw-25g-router",
      "to": "sw-25g-livingroom",
      "type": "optical",
      "label": "10G Optical",
      "confirmed": true
    },
    {
      "id": "l-living-tv",
      "from": "sw-25g-livingroom",
      "to": "tv-134",
      "type": "ethernet",
      "label": "Ethernet",
      "confirmed": true
    },
    {
      "id": "l-living-ps",
      "from": "sw-25g-livingroom",
      "to": "game-190",
      "type": "ethernet",
      "label": "Ethernet",
      "confirmed": true
    },
    {
      "id": "l-living-ikea",
      "from": "sw-25g-livingroom",
      "to": "iot-174",
      "type": "ethernet",
      "label": "Ethernet",
      "confirmed": true
    },
    {
      "id": "l-living-office",
      "from": "sw-25g-livingroom",
      "to": "sw-10g-core",
      "type": "optical",
      "label": "10G Optical",
      "confirmed": true
    },
    {
      "id": "l-office-nas",
      "from": "sw-10g-core",
      "to": "srv-nas",
      "type": "10gbe",
      "label": "10G",
      "confirmed": true
    },
    {
      "id": "l-ha-115",
      "from": "srv-nas",
      "to": "ha-115",
      "type": "virtual",
      "label": "TrueNAS VM",
      "confirmed": true
    },
    {
      "id": "l-vm-55",
      "from": "srv-nas",
      "to": "vm-55",
      "type": "virtual",
      "label": "TrueNAS VM",
      "confirmed": true
    },
    {
      "id": "l-vm-30",
      "from": "srv-nas",
      "to": "vm-30",
      "type": "virtual",
      "label": "TrueNAS VM",
      "confirmed": true
    },
    {
      "id": "l-office-pc",
      "from": "sw-10g-core",
      "to": "pc-187",
      "type": "10gbe",
      "label": "10G",
      "confirmed": true
    },
    {
      "id": "l-office-mesh1",
      "from": "sw-10g-core",
      "to": "mesh-243",
      "type": "backhaul",
      "label": "AiMesh (RT-AX88U)",
      "confirmed": true
    },
    {
      "id": "l-office-spk",
      "from": "mesh-243",
      "to": "goog-173",
      "type": "wifi",
      "label": "5G Wi-Fi",
      "confirmed": true
    },
    {
      "id": "l-office-sb",
      "from": "mesh-243",
      "to": "tv-213",
      "type": "wifi",
      "label": "5G Wi-Fi",
      "confirmed": true
    },
    {
      "id": "l-office-mesh2",
      "from": "sw-10g-core",
      "to": "mesh-157",
      "type": "backhaul",
      "label": "AiMesh (RT-AX59U)",
      "confirmed": true
    },
    {
      "id": "l-kit-disp",
      "from": "mesh-157",
      "to": "goog-192",
      "type": "wifi",
      "label": "5G Wi-Fi",
      "confirmed": true
    },
    {
      "id": "l-iot-191",
      "from": "mesh-157",
      "to": "iot-191",
      "type": "wifi",
      "label": "Wi-Fi (Kitchen)",
      "confirmed": true
    },
    {
      "id": "l-office-kids",
      "from": "sw-10g-core",
      "to": "sw-25g-kids",
      "type": "optical",
      "label": "10G Optical",
      "confirmed": true
    },
    {
      "id": "l-kids-mesh",
      "from": "sw-25g-kids",
      "to": "mesh-195",
      "type": "backhaul",
      "label": "AiMesh (RT-AX57)",
      "confirmed": true
    },
    {
      "id": "l-office-pisw",
      "from": "sw-10g-core",
      "to": "sw-pi-cluster",
      "type": "2.5gbe",
      "label": "2.5G / Uplink",
      "confirmed": true
    },
    {
      "id": "l-pi-100",
      "from": "sw-pi-poe",
      "to": "pi-100",
      "type": "10gbe",
      "label": "10GbE",
      "confirmed": true
    },
    {
      "id": "l-pisw-poe",
      "from": "sw-pi-cluster",
      "to": "sw-pi-poe",
      "type": "10gbe",
      "label": "10G DAC",
      "confirmed": true
    },
    {
      "id": "l-pi-101",
      "from": "sw-pi-poe",
      "to": "pi-101",
      "type": "poe",
      "label": "PoE (Direct)",
      "confirmed": true
    },
    {
      "id": "l-poe-rep1",
      "from": "sw-pi-poe",
      "to": "poe-rep-1",
      "type": "poe",
      "label": "PoE",
      "confirmed": true
    },
    {
      "id": "l-poe-rep2",
      "from": "sw-pi-poe",
      "to": "poe-rep-2",
      "type": "poe",
      "label": "PoE",
      "confirmed": true
    },
    {
      "id": "l-pi-102",
      "from": "poe-rep-1",
      "to": "pi-102",
      "type": "poe",
      "label": "PoE",
      "confirmed": true
    },
    {
      "id": "l-pi-103",
      "from": "poe-rep-1",
      "to": "pi-103",
      "type": "poe",
      "label": "PoE",
      "confirmed": true
    },
    {
      "id": "l-pi-104",
      "from": "poe-rep-2",
      "to": "pi-104",
      "type": "poe",
      "label": "PoE",
      "confirmed": true
    },
    {
      "id": "l-pi-105",
      "from": "poe-rep-2",
      "to": "pi-105",
      "type": "poe",
      "label": "PoE",
      "confirmed": true
    },
    {
      "id": "l-mon-201",
      "from": "mesh-243",
      "to": "tv-201",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-prusa-183",
      "from": "mesh-243",
      "to": "iot-183",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-robo-206",
      "from": "gw-1",
      "to": "iot-206",
      "type": "wifi",
      "label": "Wi-Fi (Living Room)",
      "confirmed": true
    },
    {
      "id": "l-game-170",
      "from": "gw-1",
      "to": "game-170",
      "type": "wifi",
      "label": "Wi-Fi (Living Room)",
      "confirmed": true
    },
    {
      "id": "l-sony-142",
      "from": "gw-1",
      "to": "media-142",
      "type": "wifi",
      "label": "Wi-Fi (Mobile)",
      "confirmed": true
    },
    {
      "id": "l-goog-222",
      "from": "gw-1",
      "to": "goog-222",
      "type": "wifi",
      "label": "Wi-Fi (Living Room)",
      "confirmed": true
    },
    {
      "id": "l-goog-240",
      "from": "gw-1",
      "to": "goog-240",
      "type": "wifi",
      "label": "Wi-Fi (Front Yard)",
      "confirmed": true
    },
    {
      "id": "l-iot-235",
      "from": "mesh-195",
      "to": "iot-235",
      "type": "wifi",
      "label": "Wi-Fi (Bedroom 2)",
      "confirmed": true
    },
    {
      "id": "l-iot-248",
      "from": "gw-1",
      "to": "iot-248",
      "type": "wifi",
      "label": "Wi-Fi (Living Room)",
      "confirmed": true
    },
    {
      "id": "l-iot-221",
      "from": "gw-1",
      "to": "iot-221",
      "type": "wifi",
      "label": "Wi-Fi (Balcony)",
      "confirmed": true
    },
    {
      "id": "l-iot-229",
      "from": "mesh-243",
      "to": "iot-229",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-iot-249",
      "from": "mesh-176",
      "to": "iot-249",
      "type": "wifi",
      "label": "Wi-Fi (Bedroom 1)",
      "confirmed": true
    },
    {
      "id": "l-iot-130",
      "from": "mesh-243",
      "to": "iot-130",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-iot-169",
      "from": "mesh-243",
      "to": "iot-169",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-iot-117",
      "from": "mesh-243",
      "to": "iot-117",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-iot-202",
      "from": "gw-1",
      "to": "iot-202",
      "type": "wifi",
      "label": "Wi-Fi (Living Room)",
      "confirmed": true
    },
    {
      "id": "l-unk-116",
      "from": "gw-1",
      "to": "unk-116",
      "type": "wifi",
      "label": "Wi-Fi (Mobile)",
      "confirmed": true
    },
    {
      "id": "l-mob-120",
      "from": "gw-1",
      "to": "mob-120",
      "type": "wifi",
      "label": "Wi-Fi (Mobile)",
      "confirmed": true
    },
    {
      "id": "l-mob-188",
      "from": "gw-1",
      "to": "mob-188",
      "type": "wifi",
      "label": "Wi-Fi (Mobile)",
      "confirmed": true
    },
    {
      "id": "l-unk-189",
      "from": "mesh-195",
      "to": "unk-189",
      "type": "wifi",
      "label": "Wi-Fi (Bedroom 2)",
      "confirmed": true
    },
    {
      "id": "l-unk-220",
      "from": "sw-25g-kids",
      "to": "unk-220",
      "type": "10gbe",
      "label": "10GbE",
      "confirmed": true
    },
    {
      "id": "l-unk-232",
      "from": "mesh-243",
      "to": "unk-232",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-goog-141",
      "from": "gw-1",
      "to": "goog-141",
      "type": "wifi",
      "label": "Wi-Fi (Hallway)",
      "confirmed": true
    },
    {
      "id": "l-apple-194",
      "from": "mesh-243",
      "to": "apple-194",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-pc-198",
      "from": "mesh-243",
      "to": "pc-198",
      "type": "wifi",
      "label": "Wi-Fi (Office)",
      "confirmed": true
    },
    {
      "id": "l-mob-212",
      "from": "gw-1",
      "to": "mob-212",
      "type": "wifi",
      "label": "Wi-Fi (Mobile)",
      "confirmed": true
    },
    {
      "id": "l-iot-230",
      "from": "sw-25g-bedroom",
      "to": "iot-230",
      "type": "ethernet",
      "label": "Ethernet",
      "confirmed": true
    },
    {
      "id": "l-goog-156",
      "from": "mesh-157",
      "to": "goog-156",
      "type": "wifi",
      "label": "Wi-Fi (Kitchen)",
      "confirmed": true
    }
  ]
};
