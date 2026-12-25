"""AWS, Cloudflare and Azure overviews from made-up answers of the services."""
import _paths  # noqa: F401
import json
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

import azure_client
import lannoc_cloud_accounts as cloud
from lannoc_common import KeyedError, service_refused

AWS = {
    "DescribeVpcs": """<r><vpcSet><item><vpcId>vpc-1</vpcId><state>available</state><cidrBlock>10.0.0.0/16</cidrBlock>
      <cidrBlockAssociationSet><item><cidrBlock>10.0.0.0/16</cidrBlock><cidrBlockState><state>associated</state></cidrBlockState></item>
      <item><cidrBlock>192.0.2.0/24</cidrBlock><cidrBlockState><state>associated</state></cidrBlockState></item></cidrBlockAssociationSet>
      <tagSet><item><key>Name</key><value>Main</value></item></tagSet></item></vpcSet></r>""",
    "DescribeVpnConnections": """<r><vpnConnectionSet>
      <item><vpnConnectionId>vpn-1</vpnConnectionId><state>available</state><vgwTelemetry><item><status>UP</status></item><item><status>DOWN</status></item></vgwTelemetry></item>
      <item><vpnConnectionId>vpn-2</vpnConnectionId><state>available</state><vgwTelemetry><item><status>DOWN</status></item><item><status>DOWN</status></item></vgwTelemetry></item>
      <item><vpnConnectionId>vpn-3</vpnConnectionId><state>deleted</state></item></vpnConnectionSet></r>""",
}


class CloudOverviewTests(unittest.TestCase):
    def test_aws(self):
        def answer(_ak, _sk, _region, action):
            if action not in AWS:
                raise service_refused("AWS", 403, "not authorized")
            return ET.fromstring(AWS[action])
        with mock.patch.object(cloud, "_aws_ec2_query", answer):
            res = cloud.fetch_aws_overview({"enabled": True, "accessKey": "a", "secretKey": "b"}, local_cidrs=["192.0.2.0/25"])
        self.assertEqual([(v["name"], v["cidr"], v["overlaps"]) for v in res["vpcs"]], [("Main", "10.0.0.0/16, 192.0.2.0/24", ["192.0.2.0/24 ↔ 192.0.2.0/25"])])
        self.assertEqual([(v["id"], v["tunnelsUp"], v["tunnels"]) for v in res["vpns"]], [("vpn-1", 1, 2), ("vpn-2", 0, 2)])
        self.assertEqual((res["summary"]["vpnsUp"], [(e["part"], e["error_key"]) for e in res["errors"]]), (1, [("ec2s", "errServiceAnswer")]))

    def test_aws_region_cannot_change_the_host(self):
        for bad in ("x.example.com/", "eu north", "a@b"):
            with self.assertRaises(KeyedError) as e:
                cloud._region(bad)
            self.assertEqual(e.exception.key, "awsErrRegion")

    def test_cloudflare_reads_every_page(self):
        def ask(_service, url, _headers, _detail):
            if "cfd_tunnel" in url:
                return json.dumps({"result": [{"id": "t", "name": "home", "status": "healthy", "connections": [{"client_id": "c1"}] * 4}]})
            page = int(url.rsplit("page=", 1)[1])
            return json.dumps({"result": [{"id": f"{page}-{i}", "name": f"z{page}-{i}.example"} for i in range(50 if page == 1 else 7)]})
        with mock.patch.object(cloud, "_ask", ask):
            res = cloud.fetch_cloudflare_overview({"enabled": True, "apiToken": "x", "accountId": "acc"})
            without = cloud.fetch_cloudflare_overview({"enabled": True, "apiToken": "x"})
        self.assertEqual((res["summary"]["zones"], res["tunnels"][0]["connectors"], res["needsAccount"]), (57, 1, False))
        self.assertEqual((without["needsAccount"], without["tunnels"]), (True, []))

    def test_azure_shows_what_it_could_read(self):
        azure_client._TOKEN_CACHE.clear()

        def answer(url, method="GET", headers=None, body=None, timeout=12):
            if "oauth2" in url:
                return {"access_token": "tok"}
            if url.endswith("/subscriptions?api-version=2022-12-01"):
                return {"value": [{"subscriptionId": "s1", "displayName": "Lab", "state": "Enabled"}]}
            if "virtualNetworks" in url:
                return {"value": [{"id": "/subscriptions/s1/resourceGroups/rg/x/vnet", "name": "vnet", "properties": {"addressSpace": {"addressPrefixes": ["10.1.0.0/16"]}}}]}
            if "virtualMachines" in url:
                raise service_refused("Azure", 403, "AuthorizationFailed")
            return {"value": []}
        with mock.patch.object(azure_client, "_http_json", answer):
            res = azure_client.fetch_azure_overview({"enabled": True, "tenantId": "t", "clientId": "c", "clientSecret": "s"}, local_cidrs=["10.1.2.0/24"])
        self.assertEqual((res["subscriptionName"], [v["name"] for v in res["vnets"]], res["summary"]["overlapWarnings"]), ("Lab", ["vnet"], 1))
        self.assertEqual([(e["part"], e["error_key"]) for e in res["errors"]], [("vms", "errServiceAnswer")])
        self.assertEqual(azure_client.fetch_azure_overview({"enabled": True})["configured"], False)


if __name__ == "__main__":
    unittest.main()
