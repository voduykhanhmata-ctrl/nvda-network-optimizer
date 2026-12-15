# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Võ Duy Khánh
import ast
import json
import re
import unittest
from pathlib import Path


SOURCE_PATH = Path(__file__).parents[1] / "globalPlugins" / "networkOptimizer.py"


def load_network_helpers(run_process=None):
	"""Load pure connection-status, DNS config, and ping helpers without importing NVDA or wxPython."""
	tree = ast.parse(SOURCE_PATH.read_text(encoding="utf-8-sig"), filename=str(SOURCE_PATH))
	wanted_names = {
		"CONFIG_SPEC",
		"DNS_PROVIDERS",
		"PROVIDER_SETTING_BY_ID",
		"PING_BENCHMARK_COMMAND_TEMPLATE",
	}
	wanted_funcs = {
		"_pingBenchmarkCommand",
		"_measurePingTargets",
		"_formatConnectionStatus",
		"_adapterLabel",
	}
	nodes = []
	for node in tree.body:
		if isinstance(node, ast.Assign):
			if any(isinstance(t, ast.Name) and t.id in wanted_names for t in node.targets):
				nodes.append(node)
		elif isinstance(node, ast.FunctionDef) and node.name in wanted_funcs:
			nodes.append(node)

	namespace = {
		"_": lambda message: message,
		"json": json,
		"re": re,
		"_runProcess": run_process or (lambda _argv, timeout=0: (1, "")),
	}
	exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE_PATH), "exec"), namespace)
	return namespace


class NetworkHelpersTests(unittest.TestCase):

	def test_dns_providers_include_adguard_and_opendns(self):
		ns = load_network_helpers()
		provider_ids = {item[0] for item in ns["DNS_PROVIDERS"]}
		self.assertEqual(
			{"cloudflare", "google", "quad9", "adguard", "opendns"},
			provider_ids,
		)
		for provider_id in provider_ids:
			setting_key = ns["PROVIDER_SETTING_BY_ID"][provider_id]
			self.assertIn(setting_key, ns["CONFIG_SPEC"])

	def test_format_connection_status_empty(self):
		ns = load_network_helpers()
		self.assertEqual(
			"No active IPv4 network connection found.",
			ns["_formatConnectionStatus"]([]),
		)

	def test_format_connection_status_primary_and_multiple(self):
		ns = load_network_helpers()
		adapters = [
			{
				"alias": "Wi-Fi",
				"ipv4": "192.168.1.50",
				"ipv6": "fe80::1ff:fe23:4567:890a",
				"gateway": "192.168.1.1",
				"dns": "1.1.1.1",
				"has_default_route": True,
			},
			{
				"alias": "Ethernet",
				"ipv4": "10.0.0.2",
				"ipv6": "",
				"gateway": "",
				"dns": "",
				"has_default_route": False,
			},
		]
		summary = ns["_formatConnectionStatus"](adapters)
		self.assertIn("Wi-Fi", summary)
		self.assertIn("IPv4 192.168.1.50", summary)
		self.assertIn("IPv6 fe80::1ff:fe23:4567:890a", summary)
		self.assertIn("Gateway 192.168.1.1", summary)
		self.assertIn("DNS 1.1.1.1", summary)
		self.assertIn("Internet route active", summary)
		self.assertIn("2 active connections", summary)

	def test_adapter_label_includes_ipv6_when_present(self):
		ns = load_network_helpers()
		label = ns["_adapterLabel"]({
			"alias": "Wi-Fi",
			"ipv4": "192.168.1.50",
			"ipv6": "2001:db8::1",
			"dns": "1.1.1.1",
		})
		self.assertEqual(
			"Wi-Fi — IPv4: 192.168.1.50 — IPv6: 2001:db8::1 — Current DNS: 1.1.1.1",
			label,
		)

	def test_ping_benchmark_command_filters_invalid_targets(self):
		ns = load_network_helpers()
		cmd = ns["_pingBenchmarkCommand"](["192.168.1.1", "invalid;whoami", "1.1.1.1"])
		self.assertIn("'192.168.1.1', '1.1.1.1'", cmd)
		self.assertNotIn("whoami", cmd)

	def test_measure_ping_targets_parses_json_results(self):
		payload = json.dumps([
			{"Target": "192.168.1.1", "Sent": 4, "Received": 4, "LossPercent": 0, "AverageMs": 2},
			{"Target": "1.1.1.1", "Sent": 4, "Received": 3, "LossPercent": 25, "AverageMs": 18},
		])
		ns = load_network_helpers(lambda _argv, timeout=0: (0, payload))
		results = ns["_measurePingTargets"]([("Gateway", "192.168.1.1"), ("Cloudflare", "1.1.1.1")])
		self.assertEqual(
			[
				("Gateway", "192.168.1.1", 4, 4, 0, 2),
				("Cloudflare", "1.1.1.1", 4, 3, 25, 18),
			],
			results,
		)


if __name__ == "__main__":
	unittest.main()
