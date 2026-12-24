#!/usr/bin/env python3
"""Build Quantumult X rule sets from reviewed seeds and pinned source URLs.
No dependencies, no credentials, no execution of upstream content.
"""
import argparse
import fnmatch
import ipaddress
import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "scripts" / "rules.json"
KINDS = {"host", "host-suffix", "host-keyword", "host-wildcard", "ip-cidr", "ip6-cidr", "ip-asn", "user-agent", "geoip"}
DOMAIN_KINDS = {"host", "host-suffix", "host-keyword", "host-wildcard"}
BROAD = {"google.com","googleapis.com","gstatic.com","github.com","githubusercontent.com","microsoft.com","windows.net","azureedge.net","azure.com","amazonaws.com","cloudfront.net","cloudflare.com","cloudflare.net","auth0.com","sentry.io","algolia.net","segment.io","intercom.io","intercomcdn.com","launchdarkly.com","observeit.net","identrust.com","featuregates.org","apis.google.com","api.statsig.com","events.statsigapi.net","client-api.arkoselabs.com","liveperson.net","msn.com","bing.com","apple.com","icloud.com","qq.com","tencent.com","baidu.com","alipay.com","taobao.com"}
ORDER = ["Payment","Crypto","GoogleVoice","AI","ResidentialTest","ConnectivityFix","ChinaDirect","Network"]
POLICY = {"Payment":"美国住宅","Crypto":"Crypto","GoogleVoice":"美国住宅","AI":"美国住宅","ResidentialTest":"美国住宅","ConnectivityFix":"direct","ChinaDirect":"direct"}
RESIDENTIAL = {"Payment", "GoogleVoice", "AI", "ResidentialTest"}
PATHS = {k: ("Crypto.list" if k=="Crypto" else f"Modular/{k}.list") for k in ORDER}
ALIAS = "Payment.list"
HOST_RE = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
MAX_BYTES=2_000_000

def suffix(domain, root):
    return domain==root or domain.endswith("."+root)

def parse(raw, mode="qx"):
    out=[]
    for lineno,line in enumerate(raw.splitlines(),1):
        line=line.strip()
        if not line or line.startswith(("#",";","//")): continue
        if mode=="plain":
            k,v=("host-suffix",line[2:]) if line.startswith("+.") else ("host",line)
            p=None
        else:
            parts=[x.strip() for x in line.split(",")]
            if len(parts)<2: raise ValueError(f"bad line {lineno}: {line[:100]}")
            k,v=parts[:2]; p=parts[2] if len(parts)>2 else None
            k=k.lower().replace("domain","host")
        if k not in KINDS: raise ValueError(f"unsupported type {k} (line {lineno})")
        if k!="user-agent": v=v.lower()
        if k in {"host","host-suffix"}:
            v=v.rstrip(".")
            if not HOST_RE.fullmatch(v) and not (k=="host" and v=="localhost") and not (k=="host-suffix" and v in {"local","cn","ms"}):
                raise ValueError(f"invalid domain {v!r}")
        elif k=="host-keyword":
            if not re.fullmatch(r"[a-z0-9._-]+",v): raise ValueError(f"invalid keyword {v!r}")
        elif k=="host-wildcard":
            if not re.fullmatch(r"[a-z0-9.*?-]+",v): raise ValueError(f"invalid wildcard {v!r}")
        elif k in {"ip-cidr","ip6-cidr"}:
            net=ipaddress.ip_network(v,strict=True)
            if net.version!=(6 if k=="ip6-cidr" else 4): raise ValueError("IP family mismatch")
            v=str(net)
        elif k=="ip-asn" and (not v.isdigit() or int(v)<1): raise ValueError(f"bad ASN {v}")
        elif k=="geoip" and not re.fullmatch(r"[a-z]{2}",v): raise ValueError(f"bad geoip {v}")
        out.append((k,v,p))
    return out

def allowed(rule, spec):
    k,v,_=rule
    if k not in spec["kinds"]: return False
    if spec.get("exclude") and v in spec["exclude"]: return False
    if "roots" in spec or "exact" in spec or "regex" in spec:
        # Do not import broad public-suffix rules just because they match a subdomain.
        if not (any(suffix(v,r) for r in spec.get("roots",[])) or v in spec.get("exact",[]) or any(re.fullmatch(r,v) for r in spec.get("regex",[]))):
            return False
    return True

# Volcengine uses shared API/CDN suffixes in both domestic and overseas regions.
# Scope ChinaDirect to reviewed Mainland service/tenant branches. Do not accept
# a broad parent from an upstream China list, even if it arrives later.
VOLCENGINE_SHARED_ROOTS = (
    "volcengineapi.com", "volcengine-api.com", "volcvideo.com",
    "vecdnlb.com", "vedcdnlb.com", "volcfcdndvs.com", "bytelb.com",
)
VOLCENGINE_DOMESTIC_SUFFIXES = (
    "cn-beijing.volcengineapi.com", "cn-shanghai.volcengineapi.com", "cn-guangzhou.volcengineapi.com",
    "cn-beijing.volcengine-api.com", "cn-shanghai.volcengine-api.com", "cn-guangzhou.volcengine-api.com",
    "vod.cn-north-1.volcvideo.com",
    "feishu.cn.ct.c.vecdnlb.com", "toutiaoapi.com.ct.c.vecdnlb.com",
    "meitu.com.c.vedcdnlb.com", "meiyan.com.c.vedcdnlb.com",
    "suning.com.c.vedcdnlb.com", "music.163.com.c.vedcdnlb.com", "zhangle.com.c.vedcdnlb.com",
    "huya.com.c.volcfcdndvs.com", "netease.com.c.volcfcdndvs.com",
)
VOLCENGINE_DOMESTIC_HOSTS = ("rtc.volcengineapi.com",)

def safe_volcengine_china_rule(k,v):
    if k in {"host-keyword","host-wildcard"}:
        # Broad word/pattern matches also include overseas cloud customers.
        if any(token in v for token in ("volcengine","volcvideo","vegslb","vecdnlb","vedcdnlb","volcfcdndvs","bytelb")) or v=="volc":
            return False
    if k in {"host","host-suffix"} and any(suffix(v,root) for root in VOLCENGINE_SHARED_ROOTS):
        return any(suffix(v,root) for root in VOLCENGINE_DOMESTIC_SUFFIXES) or (k=="host" and v in VOLCENGINE_DOMESTIC_HOSTS)
    return True

def safe_for_group(group,k,v):
    if group=="Network": return True
    if group in {"Payment","Crypto","AI","GoogleVoice","ResidentialTest"}:
        if k not in {"host","host-suffix"}: return False
        if k=="host-suffix" and v in BROAD: return False
        if group=="AI" and v in {"static.cloudflareinsights.com","cdn.usefathom.com","browser-intake-datadoghq.com"}: return False
        # Meta AI receives scoped service roots, never the parent social-network
        # roots that would redirect unrelated Meta products to residential.
        if group=="AI" and v in {"meta.com","facebook.com","facebook.net","fb.com","fbcdn.net","instagram.com","cdninstagram.com","messenger.com","whatsapp.com","whatsapp.net","threads.net","threads.com"}: return False
        # AI/overseas sources must not override the domestic AI category.
        if group=="AI" and any(suffix(v,r) for r in ("qwen.ai","qwen.com","qwenlm.ai","kimi.ai","moonshot.ai","minimax.io","coze.com","doubao.com","deepseek.com","zhipuai.cn","trae.ai")):
            return False
    if group=="ChinaDirect" and (k not in {"host","host-suffix"} or not safe_volcengine_china_rule(k,v) or any(suffix(v, root) for root in CONNECTIVITY_EXCLUDED) or (k=="host-suffix" and v in CHINA_EXTERNAL_SUFFIXES)): return False
    if group=="ChinaDirect" and (k in {"ip-asn","user-agent"} or v in {"ms","microsoft","windows.net","windows-*.net","cloudflareprod.com","cloudflarestaging.com","cloudflarestoragegw.com"}): return False
    if group=="ConnectivityFix" and (k not in {"host","host-suffix"} or (k=="host-suffix" and v in BROAD) or any(suffix(v, root) for root in CONNECTIVITY_EXCLUDED)): return False
    return True

def retrieve(spec, fixture):
    if fixture:
        return (fixture/spec["id"]).read_text(encoding="utf-8")
    url=spec["url"]; u=urlparse(url)
    if u.scheme!="https" or u.hostname!="raw.githubusercontent.com" or u.username or u.password or u.query or u.fragment: raise ValueError(f"not an approved source URL: {url}")
    req=urllib.request.Request(url,headers={"User-Agent":"QuantumultX-Rules-Updater/1.0","Accept":"text/plain"})
    with urllib.request.urlopen(req,timeout=30) as response:
        if response.status!=200 or urlparse(response.geturl()).hostname!="raw.githubusercontent.com": raise ValueError(f"unsafe source response {url}")
        b=response.read(MAX_BYTES+1)
    if len(b)>MAX_BYTES: raise ValueError(f"oversize source {url}")
    return b.decode("utf-8-sig")

# Unbreak exceptions for overseas Google services should bypass ad blocking
# through the ordinary airport group, not a domestic direct connection or residential exit.
# Analytics/attribution are not blanket connectivity exceptions. Let the normal
# ad-blocking and routing resources decide; never re-introduce them from Unbreak.
CONNECTIVITY_EXCLUDED = ("analytics.strava.com", "app.adjust.com", "app.appsflyer.com")
# These exact suffixes already have a dedicated, earlier remote business group
# in the recommended configuration. Do not duplicate them in ChinaDirect.
CHINA_EXTERNAL_SUFFIXES = {"aaplimg.com", "akadns.net", "beatsbydre.com", "me.com", "mzstatic.com", "biliintl.com"}
BILI_VIDEO_ROOTS = ("bilivideo.cn", "bilivideo.com", "bilivideo.net")
GOOGLE_CONNECTIVITY_ROOTS = ("google.com", "googleapis.com", "google", "gstatic.com",
                             "googleusercontent.com", "googlevideo.com",
                             "googletraveladservices.com", "googleadservices.com")

def connectivity_policy(v):
    if any(suffix(v, root) for root in BILI_VIDEO_ROOTS): return "哔哩哔哩"
    return "全球加速" if any(suffix(v, root) for root in GOOGLE_CONNECTIVITY_ROOTS) else "direct"

def normalize_group(group, rows):
    result={}
    for k,v,p in rows:
        if not safe_for_group(group,k,v): continue
        policy=p if group=="Network" else connectivity_policy(v) if group=="ConnectivityFix" else POLICY[group]
        if group=="Network" and policy not in {"direct","reject"}: raise ValueError("unexpected Network policy")
        if group=="Network" and k in {"ip-cidr","ip6-cidr"}:
            # Only manually reviewed generic routes can enter Network; no residential addresses.
            if (k,v,policy) not in NETWORK_ALLOWED: raise ValueError(f"unexpected Network route {v}")
        key=(k,v)
        if key in result and result[key]!=policy: raise ValueError(f"conflicting policy: {key}")
        result[key]=policy
    # Remove same-policy exact/child rules covered by a parent suffix inside this group.
    # Leave explicit keyword/wildcard rows as distinct matchers.
    parents={v:p for (k,v),p in result.items() if k=="host-suffix"}
    for (k,v),p in list(result.items()):
        if k not in {"host","host-suffix"}: continue
        labels=v.split(".")
        for i in range(0 if k=="host" else 1,len(labels)):
            if parents.get(".".join(labels[i:]))==p:
                del result[(k,v)]
                break
    return result

NETWORK_ALLOWED = {
    ("ip-cidr",v,"direct") for v in ["10.0.0.0/8","127.0.0.0/8","169.254.0.0/16","172.16.0.0/12","192.168.0.0/16","100.64.0.0/10","224.0.0.0/4","255.255.255.255/32","182.254.116.0/24"]
} | {("ip6-cidr","::/0","reject")}

def covered_by(r, key):
    k,v=r; t,d=key
    if t not in {"host","host-suffix"}: return False
    if k=="host": return t=="host" and v==d
    if k=="host-suffix": return suffix(d,v)
    if k=="host-keyword" and t=="host": return v in d
    if k=="host-wildcard" and t=="host": return fnmatch.fnmatchcase(d,v)
    return False

def build(cfg,fixture):
    rows={g:parse("\n".join(cfg["manual"][g])) for g in ORDER}
    source_stats=[]
    for spec in cfg["sources"]:
        raw=retrieve(spec,fixture)
        parsed=parse(raw,spec.get("format","qx"))
        if not spec["minimum"]<=len(parsed)<=spec.get("maximum",20000):
            raise ValueError(f"source {spec['id']} abnormal size: {len(parsed)}")
        accepted=[x for x in parsed if allowed(x,spec) and safe_for_group(spec["group"],*x[:2])]
        if len(accepted)<spec.get("minimum_accepted",1):
            raise ValueError(f"source {spec['id']} too few accepted rules")
        rows[spec["group"]].extend(accepted)
        source_stats.append((spec["id"],len(parsed),len(accepted)))
    groups={g:normalize_group(g,rows[g]) for g in ORDER}
    # Priorities match the distributed .conf. Remove lower-priority exact/fully
    # shadowed domain rules; retain broad later rules when only their subset is overridden.
    earlier={}
    suppressed=[]
    for group in ORDER:
        rules=groups[group]
        for key in list(rules):
            if key in earlier:
                suppressed.append((group,key,earlier[key]))
                del rules[key]; continue
            if key[0] in {"host","host-suffix"}:
                covering=next((g for k,g in earlier.items() if covered_by(k,key)),None)
                if covering:
                    suppressed.append((group,key,covering))
                    del rules[key]
        earlier.update({k:group for k in rules})
    # Verify no conflicts, required services and legitimate policy groups.
    tests=cfg["required_matches"]
    for domain,wanted in tests.items():
        actual=next((g for g in ORDER if any(covered_by(k,("host",domain)) for k in groups[g])),None)
        if actual!=wanted: raise ValueError(f"route regression {domain}: {actual}, expected {wanted}")
    # Test the policy as well as the selected group, so a source update cannot
    # silently switch an overseas connectivity exception back to direct.
    for domain,wanted in cfg.get("required_policies", {}).items():
        actual=next((p for g in ORDER for k,p in groups[g].items()
                     if covered_by(k,("host",domain))),None)
        if actual!=wanted: raise ValueError(f"policy regression {domain}: {actual}, expected {wanted}")
    for g,minn in cfg["minimum_output"].items():
        if len(groups[g])<minn: raise ValueError(f"output {g} too small: {len(groups[g])}")
    assert sum(map(len,groups.values()))==len(earlier)
    return groups,source_stats,suppressed

def render(group,rules,alias=False):
    label={"Payment":"国际电子支付","Crypto":"数字资产","GoogleVoice":"Google Voice","AI":"海外 AI","ResidentialTest":"住宅出口测试","ConnectivityFix":"连接修正","ChinaDirect":"国内直连","Network":"基础网络"}[group]
    lines=[f"# Quantumult X | {label}", "# 由 scripts/update_rules.py 生成；人工维护请编辑 scripts/rules.json，勿直接修改生成文件。","# 来源、适用范围与许可：Modular/SOURCES.txt",f"# RULES: {len(rules)}"]
    if group=="Network": lines.append("# 混合策略；不要使用 force-policy。仅通用路由，不包含住宅网关。")
    if group=="ConnectivityFix": lines.append("# 混合策略：Google 接口走全球加速，B站视频走哔哩哔哩，其余按已审核例外直连。禁止 force-policy。")
    if alias: lines.append("# 根目录旧订阅兼容镜像：与 Modular/Payment.list 使用同一数据；两者只订阅一个。")
    if group=="ResidentialTest": lines.append("# 仅出口检测用途；不需要时禁用此远程资源。")
    lines.append("")
    order={"host":0,"host-suffix":1,"host-keyword":2,"host-wildcard":3,"user-agent":4,"ip-asn":5,"ip-cidr":6,"ip6-cidr":7,"geoip":8}
    for (k,v),p in sorted(rules.items(),key=lambda item:(order[item[0][0]],item[0][1])):
        p="Payment" if alias else p
        tun=", via-interface=%TUN%" if group in RESIDENTIAL and not alias else ""
        lines.append(f"{k}, {v}, {p}{tun}")
    return "\n".join(lines)+"\n"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--fixtures",type=Path,help="offline source snapshots for tests")
    parser.add_argument("--check",action="store_true",help="validate and fail if files not up to date")
    args=parser.parse_args()
    cfg=json.loads(CONFIG.read_text(encoding="utf-8"))
    groups,stats,suppressed=build(cfg,args.fixtures)
    outputs={PATHS[g]:render(g,r) for g,r in groups.items()}
    outputs[ALIAS]=render("Payment",groups["Payment"],alias=True)
    # Counts are generated deterministically; a no-change run must not create commits.
    readme=(ROOT/"Modular/README.md").read_text(encoding="utf-8")
    for g in ORDER:
        if g=="Crypto": continue
        pat=r"(\| \["+re.escape(g)+r"\.list\]\([^\n]+\) \| [^\n]+? \| )\d+( \|)"
        readme,n=re.subn(pat,lambda m:m[1]+str(len(groups[g]))+m[2],readme)
        if n!=1: raise ValueError(f"README count row missing: {g}")
    outputs["Modular/README.md"]=readme
    for p,content in outputs.items():
        if "\x00" in content or any(x in content for x in ("socks5=", "https://sub.store/download/", "p12=")):
            raise ValueError(f"unexpected sensitive material in {p}")
    changes=[p for p,v in outputs.items() if not (ROOT/p).is_file() or (ROOT/p).read_text(encoding="utf-8")!=v]
    # Growth/drop guard against bad sources and accidental major routing changes.
    for g in ORDER:
        path=ROOT/PATHS[g]
        if path.is_file() and "# RULES:" in path.read_text(encoding="utf-8"):
            previous=len(parse(path.read_text(encoding="utf-8")))
            now=len(groups[g])
            if now < previous * .80 or now > max(previous*1.5,previous+20):
                raise ValueError(f"large output change for {g}: {previous} -> {now}; review and adjust manually")
    print(json.dumps({"counts":{k:len(v) for k,v in groups.items()},"sources":stats,"shadowed":len(suppressed),"changed":changes},ensure_ascii=False))
    if args.check:
        if changes: sys.exit(2)
    else:
        for p in changes: (ROOT/p).write_text(outputs[p],encoding="utf-8")

if __name__=="__main__":
    try: main()
    except Exception as e:
        print(f"Rule update aborted; existing published files preserved: {e}",file=sys.stderr)
        sys.exit(1)
