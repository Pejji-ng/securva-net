#!/usr/bin/env python3
"""securva-check: the Securva pre-launch gate for every Pejji build.

  securva-check <built-site-dir> [--site NAME] [--live DOMAIN]

Exit 0 = PASS (deploy may go ahead), 1 = FAIL (deploy must stop).
Checks the exact files that will be published (static output), and with --live also the
live response headers after a deploy. Every run is logged to ~/infra-watch/securva-checks.log.
Same checks as the old pejji-sites CI "Pejji Security Check", plus exposed-file and secret rules.
"""
import os, re, sys, json, datetime, urllib.request

REQUIRED_HEADERS = ["content-security-policy", "x-content-type-options", "referrer-policy", "permissions-policy"]
SECRET_RX = [
    (r"sk_live_[0-9a-zA-Z]{10,}", "Paystack/Stripe live secret key"),
    (r"sk_test_[0-9a-zA-Z]{10,}", "Paystack/Stripe test secret key"),
    (r"FLWSECK[-_][0-9a-zA-Z-]{10,}", "Flutterwave secret key"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"gh[pousr]_[0-9A-Za-z]{30,}", "GitHub token"),
    (r"xox[baprs]-[0-9A-Za-z-]{10,}", "Slack token"),
    (r"sk-ant-[0-9A-Za-z_-]{20,}", "Anthropic key"),
    (r"sk-[A-Za-z0-9]{40,}", "OpenAI-style key"),
    (r"(?i)(api[_-]?secret|secret[_-]?key|access[_-]?token|passwd|password)\s*[:=]\s*['\"](?=[^'\"\s]*\d)[^'\"\s]{12,}['\"]", "hard-coded secret"),
]
BAD_FILES = re.compile(r"(^|/)(\.env[^/]*|\.git(/|$)|\.DS_Store|.*\.bak[^/]*|.*\.sql|.*\.zip|.*\.tgz|.*\.tar(\.gz)?|.*\.pem|.*\.key|id_rsa.*|.*\.log|node_modules/|README[^/]*|[^/]*\.md)")
TEXT_EXT = (".html", ".htm", ".js", ".mjs", ".json", ".css", ".txt", ".xml", ".svg", ".webmanifest", "_headers", "_redirects")
TRACKERS = re.compile(r"googletagmanager\.com|gtag\(|connect\.facebook\.net|fbq\(|clarity\.ms|hotjar")
CONSENT = re.compile(r"(?i)cookie[-_ ]?(consent|banner)|consent[-_ ]?(banner|accept)|analytics_storage|data-consent")

def run(d, site, live):
    fails, warns, passes = [], [], []
    d = os.path.abspath(d)
    if not os.path.isfile(os.path.join(d, "index.html")):
        fails.append("no index.html in " + d)
    # 1. security headers in _headers
    hp = os.path.join(d, "_headers")
    if os.path.isfile(hp):
        h = open(hp, errors="replace").read().lower()
        miss = [x for x in REQUIRED_HEADERS if x not in h]
        if "x-frame-options" not in h and "frame-ancestors" not in h: miss.append("x-frame-options/frame-ancestors")
        (fails if miss else passes).append(("missing headers: " + ", ".join(miss)) if miss else "security headers present")
        if "strict-transport-security" not in h: warns.append("no HSTS in _headers (Cloudflare edge may add it)")
    else:
        fails.append("no _headers file (security headers)")
    # 2. exposed files + 3. secrets + 4. debug info
    tracker_pages, consent_seen = [], False
    for dp, dn, fn in os.walk(d):
        for f in fn:
            p = os.path.join(dp, f); rel = os.path.relpath(p, d)
            if BAD_FILES.search(rel): fails.append("file must not be public: " + rel); continue
            if not (f.endswith(TEXT_EXT) or f in TEXT_EXT) or os.path.getsize(p) > 5_000_000: continue
            t = open(p, errors="replace").read()
            for rx, what in SECRET_RX:
                m = re.search(rx, t)
                if m: fails.append("%s in %s" % (what, rel))
            if f.endswith((".html", ".htm")):
                if re.search(r"(?i)stack ?trace|debug mode|traceback \(most recent", t): fails.append("debug info in " + rel)
                if TRACKERS.search(t): tracker_pages.append(rel)
            if CONSENT.search(t): consent_seen = True
    # 5. NDPA: trackers only with a consent step
    if tracker_pages and not consent_seen:
        fails.append("NDPA: tracking scripts (%s) with no cookie consent" % ", ".join(tracker_pages[:3]))
    else:
        passes.append("NDPA consent ok" if tracker_pages else "no third-party trackers")
    if not any(x.startswith("file must") or " in " in x for x in fails): passes.append("no secrets / exposed files")
    # 6. optional live header check (after deploy)
    if live:
        try:
            r = urllib.request.urlopen(urllib.request.Request("https://" + live + "/", headers={"User-Agent": "Mozilla/5.0 securva-check"}), timeout=20)
            lh = {k.lower() for k in r.headers.keys()}
            miss = [x for x in REQUIRED_HEADERS if x not in lh]
            (fails if miss else passes).append(("live missing: " + ", ".join(miss)) if miss else "live headers present")
            if "strict-transport-security" not in lh: warns.append("live: no HSTS")
        except Exception as e:
            fails.append("live check error: " + str(e)[:80])
    ok = not fails
    rec = {"at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "site": site or os.path.basename(d), "dir": d,
           "result": "PASS" if ok else "FAIL", "fails": fails, "warns": warns, "passes": passes}
    log = os.path.expanduser("~/infra-watch/securva-checks.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    open(log, "a").write(json.dumps(rec) + "\n")
    print("SECURVA CHECK %s: %s" % (rec["site"], rec["result"]))
    for x in passes: print("  [PASS] " + x)
    for x in warns: print("  [WARN] " + x)
    for x in fails: print("  [FAIL] " + x)
    return ok, rec

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0].startswith("-"): print(__doc__); sys.exit(2)
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    ok, _ = run(a[0], opt("--site"), opt("--live"))
    sys.exit(0 if ok else 1)
