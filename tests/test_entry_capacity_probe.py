import unittest

from probe_gateway_list_entries import is_capacity_rejection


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
