import unittest
from unittest.mock import patch
import json
from pathlib import Path
from update_rules import parse, normalize_group, allowed, safe_for_group, covered_by, build, ROOT, connectivity_policy

class RuleTests(unittest.TestCase):
    def test_normalize_and_dedupe(self):
        rows=parse("HOST-SUFFIX,Example.COM,old\nDOMAIN,api.example.com,old\nHOST-SUFFIX,example.com,old\n")
        self.assertEqual(normalize_group("AI",rows),{("host-suffix","example.com"):"美国住宅"})
    def test_no_global_service_match(self):
        for host in ("googleapis.com","windows.net","auth0.com","sentry.io","stripe.com"):
            if host=="stripe.com": continue
            self.assertFalse(safe_for_group("AI","host-suffix",host))
        self.assertFalse(safe_for_group("AI","host-keyword","openai"))
        self.assertFalse(safe_for_group("AI","host-suffix","qwen.ai"))
        self.assertFalse(safe_for_group("ChinaDirect","host-keyword","microsoft"))
        self.assertFalse(safe_for_group("ChinaDirect","host-suffix","windows.net"))
        self.assertTrue(safe_for_group("ChinaDirect","host-suffix","cn"))
    def test_sources_scope(self):
        spec={"kinds":["host","host-suffix"],"roots":["example.com"]}
        self.assertTrue(allowed(("host","api.example.com",None),spec))
        self.assertFalse(allowed(("host-suffix","com",None),spec))
        self.assertFalse(allowed(("host-suffix","example.com.bad.com",None),spec))
    def test_domain_validation(self):
        for invalid in ("host, a.example.com:443, proxy","host, https://a.example.com, proxy","host-suffix, com, proxy","<html>not a ruleset</html>"):
            with self.assertRaises(ValueError): parse(invalid)
    def test_network_guard(self):
        with self.assertRaises(ValueError):
            normalize_group("Network",parse("ip-cidr, 203.0.113.1/32, direct"))
        with self.assertRaises(ValueError):
            normalize_group("Network",parse("ip6-cidr, ::/0, direct"))
    def test_suffix_boundary(self):
        self.assertTrue(covered_by(("host-suffix","stripe.com"),("host","api.stripe.com")))
        self.assertFalse(covered_by(("host-suffix","stripe.com"),("host","notstripe.com")))
        self.assertFalse(covered_by(("host","x.example.com"),("host-suffix","x.example.com")))
    def test_upstream_failure_is_closed(self):
        cfg=json.loads((ROOT/"scripts/rules.json").read_text())
        with patch("update_rules.retrieve",return_value=""):
            with self.assertRaises(ValueError): build(cfg,None)
        with patch("update_rules.retrieve",side_effect=OSError("network failure")):
            with self.assertRaises(OSError): build(cfg,None)
    def test_connectivity_mixed_policy(self):
        rows=parse("DOMAIN,mtalk.google.com,direct\nHOST,mtalk.google.com,direct\nHOST,alt8-mtalk.google.com,direct\nHOST-SUFFIX,blog.google,direct\nHOST,news.blog.google,direct\nHOST,update.googleapis.com,direct\nHOST-SUFFIX,bilivideo.com,foreign\nHOST,sub.store,foreign\nHOST,notgoogle.com,direct")
        groups=normalize_group("ConnectivityFix",rows)
        self.assertEqual(groups[("host","mtalk.google.com")],"全球加速")
        self.assertEqual(groups[("host","alt8-mtalk.google.com")],"全球加速")
        self.assertEqual(groups[("host","update.googleapis.com")],"全球加速")
        self.assertEqual(groups[("host-suffix","blog.google")],"全球加速")
        self.assertNotIn(("host","news.blog.google"),groups)
        self.assertEqual(groups[("host-suffix","bilivideo.com")],"哔哩哔哩")
        self.assertEqual(groups[("host","sub.store")],"direct")
        self.assertEqual(groups[("host","notgoogle.com")],"direct")
        self.assertEqual(connectivity_policy("google.cn"),"direct")
        self.assertFalse(safe_for_group("ConnectivityFix","host-suffix","google.com"))
    def test_volcengine_domestic_scope(self):
        for value in ("vegslb.com","volcengine.com","cn-beijing.volcengineapi.com",
                      "cn-shanghai.volcengine-api.com","feishu.cn.ct.c.vecdnlb.com",
                      "meitu.com.c.vedcdnlb.com","vod.cn-north-1.volcvideo.com"):
            self.assertTrue(safe_for_group("ChinaDirect","host-suffix",value))
        self.assertTrue(safe_for_group("ChinaDirect","host","rtc.volcengineapi.com"))
        for value in ("volcengineapi.com","volcengine-api.com","volcvideo.com","vecdnlb.com",
                      "vedcdnlb.com","volcfcdndvs.com","bytelb.com",
                      "ap-southeast-1.volcengineapi.com","cn-hongkong.volcengineapi.com",
                      "growone.sg.c.vecdnlb.com","bd-l7-online-global-meitu.s.vedcdnlb.com"):
            self.assertFalse(safe_for_group("ChinaDirect","host-suffix",value))
        self.assertFalse(safe_for_group("ChinaDirect","host","open-ap-singapore-1.volcengineapi.com"))
        self.assertFalse(safe_for_group("ChinaDirect","host-keyword","volcengine"))
        self.assertFalse(safe_for_group("ChinaDirect","host-wildcard","*.vecdnlb.com"))
        rows=parse("HOST-SUFFIX,vegslb.com,other\nHOST,edge-probe.vegslb.com,other\nHOST-SUFFIX,vecdnlb.com,direct\nHOST-SUFFIX,feishu.cn.ct.c.vecdnlb.com,direct")
        self.assertEqual(normalize_group("ChinaDirect",rows),{
            ("host-suffix","vegslb.com"):"direct",("host-suffix","feishu.cn.ct.c.vecdnlb.com"):"direct"})
    def test_china_keywords_never_reintroduced(self):
        for match in (".tmall.com","alicdn","alipay","aliyun","baidu","beplay","officecdn","taobao"):
            self.assertFalse(safe_for_group("ChinaDirect","host-keyword",match))
        self.assertFalse(safe_for_group("ChinaDirect","host-wildcard","*alipay*"))
        self.assertTrue(safe_for_group("ChinaDirect","host-suffix","alipay.com"))
    def test_tracker_exceptions_and_video_policy(self):
        for d in ("analytics.strava.com","app.adjust.com","app.appsflyer.com"):
            self.assertFalse(safe_for_group("ConnectivityFix","host",d))
            self.assertFalse(safe_for_group("ChinaDirect","host",d))
        for root in ("bilivideo.cn","bilivideo.com","bilivideo.net"):
            self.assertEqual(connectivity_policy(root),"哔哩哔哩")
            self.assertEqual(connectivity_policy("edge."+root),"哔哩哔哩")
        self.assertEqual(connectivity_policy("notbilivideo.com"),"direct")
    def test_dedicated_business_suffixes_not_in_china(self):
        for root in ("aaplimg.com","akadns.net","beatsbydre.com","me.com","mzstatic.com","biliintl.com"):
            self.assertFalse(safe_for_group("ChinaDirect","host-suffix",root))
    def test_meta_ai_allowlist_scope_and_dedupe(self):
        from update_rules import render
        roots=("ai.meta.com","aidemos.meta.com","llama.com","meta.ai","metaaiusercontent.com","metaaivm.com","muse.ai","vibes.ai")
        cfg=json.loads((ROOT/"scripts/rules.json").read_text())
        source=next(x for x in cfg["sources"] if x["id"]=="Meta-AI")
        for root in roots:
            self.assertTrue(allowed(("host-suffix",root,None),source))
            self.assertTrue(safe_for_group("AI","host-suffix",root))
            self.assertIn("host-suffix, "+root+", 美国住宅",cfg["manual"]["AI"])
            self.assertEqual(cfg["required_matches"][root],"AI")
            self.assertEqual(cfg["required_policies"][root],"美国住宅")
        for parent in ("meta.com","facebook.com","facebook.net","fb.com","fbcdn.net","instagram.com","cdninstagram.com","messenger.com","whatsapp.com","whatsapp.net","threads.net","threads.com"):
            self.assertFalse(allowed(("host-suffix",parent,None),source))
            self.assertFalse(safe_for_group("AI","host-suffix",parent))
        for host in ("notmetaaivm.com","meta.ai.example.com","www.facebook.com"):
            self.assertFalse(allowed(("host",host,None),source))
        rules=normalize_group("AI",parse("host-suffix, metaaivm.com, proxy\nhost, hatch.metaaivm.com, direct\nhost-suffix, metaaivm.com, other"))
        self.assertEqual(rules,{("host-suffix","metaaivm.com"):"美国住宅"})
        payload=render("AI",rules)
        self.assertIn("host-suffix, metaaivm.com, 美国住宅, via-interface=%TUN%",payload)
        self.assertNotIn("hatch.metaaivm.com",payload)
        self.assertEqual(cfg["required_matches"]["hatch.metaaivm.com"],"AI")
    def test_manual_network_policy(self):
        rows=parse("host, localhost, direct\nip6-cidr, ::/0, reject")
        self.assertEqual(normalize_group("Network",rows)[("ip6-cidr","::/0")],"reject")

if __name__=="__main__":
    unittest.main()
