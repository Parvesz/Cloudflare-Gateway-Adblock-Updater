import unittest

from repair_list_descriptions import build_repair_plan


class MetadataRepairPlanTests(unittest.TestCase):
    def setUp(self):
        self.ids = [
            "00000000-0000-0000-0000-000000000001",
            "00000000-0000-0000-0000-000000000002",
            "00000000-0000-0000-0000-000000000003",
        ]
        self.lists = [
            {
                "id": self.ids[0], "name": "Hagezi_Pro++_List_1",
                "description": "Hagezi Pro++ Chunk 1/277", "count": 1000,
            },
            {
                "id": self.ids[1], "name": "Hagezi_Pro++_List_2",
                "description": "Hagezi Pro++ Chunk 2/3", "count": 1000,
            },
            {
                "id": self.ids[2], "name": "Hagezi_Pro++_List_3",
                "description": "Hagezi Pro++ Chunk 3/277", "count": 753,
            },
        ]
        self.policy = {
            "id": "managed-policy",
            "name": "Hagezi Pro++",
            "traffic": "any(dns.domains[*] in $" + self.ids[0] + " or $" +
                       self.ids[1] + " or $" + self.ids[2] + ")",
        }
        self.rules = [self.policy]

    def test_plan_only_changes_stale_descriptions(self):
        plan = build_repair_plan(self.lists, self.policy, self.rules)
        self.assertEqual(len(plan), 2)
        self.assertEqual(plan[0]["new_description"], "Hagezi Pro++ Chunk 1/3")
        self.assertEqual(plan[1]["new_description"], "Hagezi Pro++ Chunk 3/3")
        self.assertEqual(plan[0]["item_count"], 1000)

    def test_refuses_noncontiguous_chunk_numbers(self):
        bad = [dict(item) for item in self.lists]
        bad[2]["name"] = "Hagezi_Pro++_List_4"
        with self.assertRaises(ValueError):
            build_repair_plan(bad, self.policy, self.rules)

    def test_refuses_unrecognized_descriptions(self):
        bad = [dict(item) for item in self.lists]
        bad[0]["description"] = "Manually managed"
        with self.assertRaises(ValueError):
            build_repair_plan(bad, self.policy, self.rules)

    def test_refuses_lists_referenced_by_another_policy(self):
        other = {
            "id": "other-policy", "name": "Other policy",
            "traffic": "any(dns.domains[*] in $" + self.ids[0] + ")",
        }
        with self.assertRaises(ValueError):
            build_repair_plan(self.lists, self.policy, [self.policy, other])

    def test_refuses_policy_list_reference_mismatch(self):
        bad_policy = dict(self.policy, traffic="any(dns.domains[*] in $" + self.ids[0] + ")")
        with self.assertRaises(ValueError):
            build_repair_plan(self.lists, bad_policy, [bad_policy])


if __name__ == "__main__":
    unittest.main()
