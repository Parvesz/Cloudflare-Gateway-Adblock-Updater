import os
import unittest

os.environ.setdefault("CLOUDFLARE_API_TOKEN", "unit-test-token")
os.environ.setdefault("CLOUDFLARE_ACCOUNT_ID", "00000000000000000000000000000000")

import update_gateway as updater


class DomainParserTests(unittest.TestCase):
    def test_normalizes_case_and_trailing_dot(self):
        domains, version = updater.parse_blocklist(
            "# Version: 2026.12.04\nExample.COM\nexample.com.\nnot a domain\n"
        )
        self.assertEqual(domains, {"example.com"})
        self.assertEqual(version, "2026.12.04")

    def test_rejects_empty_or_small_source(self):
        with self.assertRaises(ValueError):
            updater.validate_blocklist_size(set(), 0, minimum_domain_count=1)
        with self.assertRaises(ValueError):
            updater.validate_blocklist_size(
                {"one.example"}, 0, minimum_domain_count=2
            )

    def test_large_shrink_requires_explicit_override(self):
        with self.assertRaises(ValueError):
            updater.validate_blocklist_size(
                {"one.example"},
                100,
                minimum_domain_count=1,
                max_shrink_percent=50,
                allow_large_shrink=False,
            )
        updater.validate_blocklist_size(
            {"one.example"},
            100,
            minimum_domain_count=1,
            max_shrink_percent=50,
            allow_large_shrink=True,
        )


class OwnershipTests(unittest.TestCase):
    def test_recognizes_legacy_and_new_lists(self):
        self.assertTrue(updater.is_managed_list(
            {
                "name": "Hagezi_Pro++_List_1",
                "description": "Hagezi Pro++ Chunk 1/246",
            },
            "Hagezi Pro++",
        ))
        self.assertTrue(updater.is_managed_list(
            {
                "name": "Hagezi_Pro++_List_2",
                "description": "Cloudflare-Gateway-Adblock-Updater; Hagezi Pro++ Chunk 2/246",
            },
            "Hagezi Pro++",
        ))
        self.assertFalse(updater.is_managed_list(
            {
                "name": "Hagezi_Pro++_List_3",
                "description": "Created manually",
            },
            "Hagezi Pro++",
        ))

    def test_policy_ownership_is_exact(self):
        self.assertTrue(updater.is_managed_policy(
            {
                "name": "Hagezi Pro++",
                "description": "Block domains from Hagezi Pro++ (246 lists, 245753 domains)",
            },
            "Hagezi Pro++",
        ))
        self.assertFalse(updater.is_managed_policy(
            {
                "name": "Hagezi Pro++",
                "description": "Personal policy",
            },
            "Hagezi Pro++",
        ))
        self.assertFalse(updater.is_managed_policy(
            {
                "name": "Block - Gambling",
                "description": "Cloudflare-Gateway-Adblock-Updater",
            },
            "Hagezi Pro++",
        ))


class PolicyHealthTests(unittest.TestCase):
    def test_detects_policy_drift(self):
        list_id = "12345678-1234-1234-1234-123456789012"
        policy = {
            "name": "Hagezi Pro++",
            "action": "block",
            "enabled": True,
            "filters": ["dns"],
            "precedence": 10000,
            "traffic": "any(dns.domains[*] in $12345678-1234-1234-1234-123456789012)",
        }
        self.assertEqual(
            updater.policy_health_issues(
                policy, "Hagezi Pro++", [list_id], 10000
            ),
            [],
        )

        policy["enabled"] = False
        issues = updater.policy_health_issues(
            policy, "Hagezi Pro++", [list_id], 10000
        )
        self.assertIn("policy is disabled", issues)

    def test_policy_write_response_must_match_expected_list_refs(self):
        expected = {
            "name": "Hagezi Pro++",
            "action": "block",
            "enabled": True,
            "filters": ["dns"],
            "precedence": 10000,
            "traffic": "any(dns.domains[*] in $12345678-1234-1234-1234-123456789012)",
        }
        self.assertTrue(updater.policy_response_matches(expected, expected))
        wrong = dict(expected, enabled=False)
        self.assertFalse(updater.policy_response_matches(wrong, expected))

    def test_projected_list_count(self):
        self.assertEqual(updater.estimate_final_list_count(246, 3, 4), 247)

    def test_quota_defaults_to_current_usage(self):
        self.assertEqual(updater.resolve_gateway_list_limit(0, 246), 246)

    def test_explicit_verified_quota_may_allow_growth(self):
        self.assertEqual(updater.resolve_gateway_list_limit(300, 246), 300)

    def test_quota_below_current_usage_is_rejected(self):
        with self.assertRaises(ValueError):
            updater.resolve_gateway_list_limit(100, 246)

    def test_negative_quota_is_rejected(self):
        with self.assertRaises(ValueError):
            updater.resolve_gateway_list_limit(-1, 246)

    def test_other_policy_list_references_are_protected(self):
        list_id = "12345678-1234-1234-1234-123456789012"
        rules = [
            {"id": "managed-rule", "traffic": "any(dns.domains[*] in $" + list_id + ")"},
            {"id": "other-rule", "traffic": "any(dns.domains[*] in $" + list_id + ")"},
        ]
        self.assertEqual(updater.referenced_list_ids(rules, {"managed-rule"}), {list_id})


if __name__ == "__main__":
    unittest.main()
