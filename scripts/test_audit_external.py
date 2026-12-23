import unittest
from audit_external import external_keys, DomainIndex, route

class ExternalAuditTests(unittest.TestCase):
    def test_normalized_and_filtered(self):
        got = external_keys("ExternalProxy", "DOMAIN-SUFFIX,example.com // comment\nHOST,api.ipify.org\nIP-CIDR6,::/0,no-resolve\n")
        self.assertEqual(got, {("host-suffix","example.com")})
    def test_ads_exceptions(self):
        got = external_keys("ExternalAds", "HOST,ad.12306.cn,reject\nHOST,sdkapp.uve.weibo.com,reject\nHOST-SUFFIX,ads.example.com,reject\n")
        self.assertEqual(got, {("host-suffix","ads.example.com")})
    def test_priorities(self):
        indexes = {
            "AI": DomainIndex({("host","api.openai.com")}),
            "ExternalAds": DomainIndex({("host-suffix","openai.com"),("host","news.example.com")}),
            "ChinaDirect": DomainIndex({("host-suffix","example.com")}),
        }
        self.assertEqual(route("api.openai.com", indexes, True), "AI")
        self.assertEqual(route("news.example.com", indexes, True), "ExternalAds")
        self.assertEqual(route("news.example.com", indexes), "ChinaDirect")
        self.assertIsNone(route("notexample.com", indexes))
    def test_wildcards_and_keywords(self):
        idx = DomainIndex({("host-wildcard","api?.example.com"),("host-keyword","abc")})
        self.assertTrue(idx.matches("api1.example.com"))
        self.assertTrue(idx.matches("foo.abc.test"))
        self.assertFalse(idx.matches("api22.example.com"))

if __name__ == "__main__":
    unittest.main()
