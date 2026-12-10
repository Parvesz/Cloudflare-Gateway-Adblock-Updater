import unittest

from probe_gateway_list_entries import GatewayAPI, ProbeError, is_capacity_rejection


class EntryCapacityVerificationTests(unittest.TestCase):
    def setUp(self):
        self.api = GatewayAPI("account-id", "token")

    def test_reads_total_count_from_paginated_items_endpoint(self):
        calls = []
        self.api.request = lambda method, url, payload=None, params=None: (
            calls.append((method, url, params))
            or {
                "status": 200,
                "body": {
                    "success": True,
                    "result_info": {"count": 1, "per_page": 1, "total_count": 1234},
                    "result": [{"value": "example.invalid"}],
                },
            }
        )
        self.assertEqual(self.api.get_count("list-id"), 1234)
        self.assertEqual(calls, [
            ("GET", f"{self.api.base}/list-id/items", {"per_page": "1"})
        ])

    def test_does_not_guess_total_from_paginated_items(self):
        self.api.request = lambda *args, **kwargs: {
            "status": 200,
            "body": {
                "success": True,
                "result_info": {"count": 1, "per_page": 1},
                "result": [{"value": "example.invalid"}],
            },
        }
        with self.assertRaises(ProbeError):
            self.api.get_count("list-id")


class EntryCapacityClassificationTests(unittest.TestCase):
    def test_explicit_maximum_items_message(self):
        self.assertTrue(is_capacity_rejection([
            {"code": 10000, "message": "Maximum number of list items reached."}
        ]))

    def test_explicit_items_limit_message(self):
        self.assertTrue(is_capacity_rejection([
            {"code": 10000, "message": "List item limit exceeded."}
        ]))

    def test_permission_error_is_not_capacity(self):
        self.assertFalse(is_capacity_rejection([
            {"code": 9109, "message": "Unauthorized to access this resource."}
        ]))

    def test_rate_limit_is_not_capacity(self):
        self.assertFalse(is_capacity_rejection([
            {"code": 10000, "message": "Rate limit exceeded; retry later."}
        ]))

    def test_generic_validation_error_is_not_capacity(self):
        self.assertFalse(is_capacity_rejection([
            {"code": 10000, "message": "Invalid domain value."}
        ]))

    def test_non_list_error_payload_is_not_capacity(self):
        self.assertFalse(is_capacity_rejection({"message": "Maximum list items reached"}))


if __name__ == "__main__":
    unittest.main()
