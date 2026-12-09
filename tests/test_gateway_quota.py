import unittest

from check_gateway_quota import is_quota_rejection


class QuotaClassificationTests(unittest.TestCase):
    def test_explicit_quota_message_is_classified(self):
        self.assertTrue(is_quota_rejection([
            {"code": 10000, "message": "Maximum number of Gateway lists reached."}
        ]))

    def test_generic_permission_error_is_not_quota(self):
        self.assertFalse(is_quota_rejection([
            {"code": 9109, "message": "Unauthorized to access this resource."}
        ]))

    def test_rate_limit_is_not_list_capacity(self):
        self.assertFalse(is_quota_rejection([
            {"code": 10000, "message": "Rate limit exceeded; retry later."}
        ]))

    def test_list_item_limit_is_not_list_count_limit(self):
        self.assertFalse(is_quota_rejection([
            {"code": 10000, "message": "Maximum number of list items reached."}
        ]))


if __name__ == "__main__":
    unittest.main()
