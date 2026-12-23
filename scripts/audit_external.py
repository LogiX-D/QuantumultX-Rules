#!/usr/bin/env python3
"""Read-only audit of upstream rules that the client still subscribes to.

Models domain matching in the documented subscription order. It does not
emulate QX's IP/UA/DNS matching, optimization options or live connectivity.
Ad overlap is advisory, because that upstream is not controlled by this repo.
"""
import argparse
import fnmatch
import itertools
import json
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse
from update_rules import ROOT, CONFIG, PATHS, parse, suffix

EXTERNAL = {
    "ExternalGitHub": "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/QuantumultX/GitHub/GitHub.list",
    "ExternalAds": "https://raw.githubusercontent.com/Cats-Team/AdRules/main/qx.conf",
    "ExternalStreaming": "https://raw.githubusercontent.com/ddgksf2013/Filter/master/Streaming.list",
    "ExternalStreamingSE": "https://raw.githubusercontent.com/ddgksf2013/Filter/master/StreamingSE.list",
    "ExternalApple": "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/QuantumultX/Apple/Apple.list",
    "ExternalProxy": "https://raw.githubusercontent.com/ConnersHua/RuleGo/master/Surge/Ruleset/Proxy.list",
}
# Must match the order in the current recommended client configuration.
ROUTE_ORDER = (
    "Payment", "Crypto", "GoogleVoice", "AI", "ResidentialTest", "ConnectivityFix",
    "ExternalGitHub", "ExternalAds", "ExternalStreaming", "ExternalStreamingSE",
    "ExternalApple", "ExternalProxy", "ChinaDirect", "Network",
)
DOMAINS = {"host", "host-suffix", "host-keyword", "host-wildcard"}
ADS_REGOUT = re.compile(r"ad\.12306\.cn|sdkapp\.uve\.weibo\.com", re.I)
PROXY_REGOUT = re.compile(r"ipify|ipleak|dnsleaktest|browserleaks|test-ipv6|ipv6-test|dnscheck\.tools|ipinfo\.io", re.I)
SAMPLES = {
    "github.com": "ExternalGitHub",
    "raw.githubusercontent.com": "ExternalGitHub",
    "api.bilibili.com": "ExternalStreamingSE",
    "c.mi.com": "ExternalProxy",
    "new.c.mi.com": "ExternalProxy",
    "support.apple.com": "ExternalApple",
    "aaplimg.com": "ExternalApple",
    "akadns.net": "ExternalApple",
    "beatsbydre.com": "ExternalApple",
    "me.com": "ExternalApple",
    "mzstatic.com": "ExternalApple",
    "biliintl.com": "ExternalStreaming",
    "www.youtube.com": "ExternalStreaming",
}

def external_text(name, fixtures=None):
    if fixtures:
        return (fixtures / name).read_text(encoding="utf-8-sig")
    url = EXTERNAL[name]
    max_bytes = 16_000_000 if name == "ExternalAds" else 2_000_000
    request = urllib.request.Request(url, headers={"User-Agent": "QuantumultX-Rules-Updater/1.1"})
    with urllib.request.urlopen(request, timeout=40) as response:
        if response.status != 200 or urlparse(response.geturl()).hostname != "raw.githubusercontent.com":
            raise ValueError("unexpected upstream response")
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("external source above audit size limit")
    return data.decode("utf-8-sig")

def external_keys(name, raw):
    keys = set()
    for line in raw.splitlines():
        line = re.split(r"\s+//", line.strip(), maxsplit=1)[0].strip()
        if not line or line.startswith(("#", "//", ";", "-")):
            continue
        parts = [x.strip() for x in line.split(",")]
        k = parts[0].lower().replace("domain", "host")
        if k not in DOMAINS or len(parts) < 2:
            continue
        if name == "ExternalAds" and ADS_REGOUT.search(line):
            continue
        if name == "ExternalProxy" and PROXY_REGOUT.search(line):
            continue
        # Only valid domain rows are included; IP/UA/unsupported rows aren't
        # interpreted as domain patterns. Invalid actual domain rows fail audit.
        for kind, value, _ in parse(line):
            keys.add((kind, value))
    if not keys:
        raise ValueError("no usable domain rules")
    return keys

class DomainIndex:
    def __init__(self, keys):
        self.keys = set(keys)
        self.exact = {v for k, v in keys if k == "host"}
        self.suffix = {v for k, v in keys if k == "host-suffix"}
        self.keyword = {v for k, v in keys if k == "host-keyword"}
        self.wildcard = {v for k, v in keys if k == "host-wildcard"}

    def matches(self, domain):
        labels = domain.lower().rstrip(".").split(".")
        domain = ".".join(labels)
        return (domain in self.exact
                or any(".".join(labels[i:]) in self.suffix for i in range(len(labels)))
                or any(k in domain for k in self.keyword)
                or any(fnmatch.fnmatchcase(domain, w) for w in self.wildcard))

def route(domain, indexes, include_ads=False):
    return next((group for group in ROUTE_ORDER
                 if (include_ads or group != "ExternalAds") and group in indexes
                 and indexes[group].matches(domain)), None)

def read_indexes(fixtures=None):
    indexes = {g: DomainIndex({(k, v) for k, v, _ in parse((ROOT / path).read_text(encoding="utf-8")) if k in DOMAINS})
               for g, path in PATHS.items()}
    for name in EXTERNAL:
        try:
            indexes[name] = DomainIndex(external_keys(name, external_text(name, fixtures)))
        except Exception as exc:
            if name != "ExternalAds":
                raise RuntimeError(f"{name}: {exc}") from exc
            print(f"AdRules: advisory source NOT checked ({type(exc).__name__}); existing ad subscription preserved.")
    return indexes

def audit(indexes, cfg):
    print("## Cross-resource domain audit")
    expected = {domain: group for domain, group in cfg["required_matches"].items() if group is not None}
    expected.update(SAMPLES)
    regressions = [(domain, group, route(domain, indexes)) for domain, group in expected.items()
                   if route(domain, indexes) != group]
    for domain, group, actual in regressions:
        print(f"ERROR {domain}: expected {group}; got {actual}")
    if regressions:
        raise ValueError(f"{len(regressions)} modeled domain route regression(s)")
    print(f"Modeled route regressions: 0 / {len(expected)} checked (excluding external ad blocking).")
    print("Exact overlapping domain keys (ordered precedence; overlaps may be intentional):")
    overlap_count = 0
    for first, later in itertools.combinations(ROUTE_ORDER, 2):
        if first not in indexes or later not in indexes:
            continue
        count = len(indexes[first].keys & indexes[later].keys)
        if count:
            overlap_count += count
            print(f"- {first} > {later}: {count}")
    print(f"Pairwise exact-key overlaps: {overlap_count}")
    if "ExternalAds" in indexes:
        affected = [d for d, g in expected.items() if g != "ExternalAds"
                    and route(d, indexes, include_ads=True) == "ExternalAds"]
        print(f"AdRules potential conflicts on sample domains: {len(affected)}")
        for domain in affected:
            print(f"- Advisory: {domain} (confirm in the client; do not broadly whitelist)")
    print("Scope: domain-order model only; live QX matching, IPv6, DNS, UDP, and TLS require device tests.")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fixtures", type=Path)
    args = p.parse_args()
    try:
        audit(read_indexes(args.fixtures), json.loads(CONFIG.read_text(encoding="utf-8")))
    except Exception as e:
        print(f"external audit failed: {e}", file=sys.stderr)
        sys.exit(1)
