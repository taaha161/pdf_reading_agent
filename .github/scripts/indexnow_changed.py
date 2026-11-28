"""Map marketing-site source changes between two commits to public URLs and submit them to IndexNow.

Usage: python indexnow_changed.py <base_sha> <head_sha> [--dry-run]

Only content/route files map to URLs. Shared layouts/components are skipped on purpose:
a site-wide resubmit on every CSS tweak would burn crawl goodwill for no ranking change.
"""
import json
import re
import subprocess
import sys
import urllib.request

SITE = "https://bankstatementscanner.com"
KEY = "b9adf4cfef144c605a24bcaac1502517"
M = "marketing/"
MAX_URLS = 200


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def bank_slug(path, sha):
    try:
        src = git("show", f"{sha}:{path}")
    except subprocess.CalledProcessError:
        return None
    m = re.search(r'^slug:\s*"?([^"\n]+)', src, re.M)
    return m.group(1).strip() if m else None


def page_route(rel):
    """src/pages/foo/bar.astro -> /foo/bar ; index -> parent ; dynamic/[x] and endpoints -> None."""
    r = rel[len("src/pages/"):]
    if "[" in r or not r.endswith((".astro", ".md", ".mdx")):
        return None
    r = re.sub(r"\.(astro|mdx?)$", "", r)
    r = re.sub(r"(^|/)index$", "", r)
    if r in ("404",) or r.startswith(("lp/", "survey")):
        return None  # noindex / not-found routes
    return "/" + r if r else "/"


def changed_urls(base, head):
    urls = set()
    rows = git("diff", "--name-status", "--no-renames", f"{base}..{head}", "--", M).splitlines()
    for row in rows:
        status, path = row.split("\t", 1)
        rel = path[len(M):]
        if status == "D":
            continue
        if m := re.match(r"src/content/blog/(.+)\.mdx?$", rel):
            urls |= {f"/blog/{m.group(1)}", "/blog"}
        elif re.match(r"src/content/banks/.+\.md$", rel):
            if slug := bank_slug(path, head):
                urls |= {f"/convert/{slug}", "/convert"}
        elif rel.startswith("src/pages/"):
            if route := page_route(rel):
                urls.add(route)
        elif rel == "src/competitors.ts":
            # Diff the slugs whose block changed; fall back to every compare page.
            diff = git("diff", "-U40", f"{base}..{head}", "--", path)
            slugs = set(re.findall(r"slug:\s*'([a-z0-9-]+)'", diff))
            urls |= {f"/compare/{s}" for s in slugs} | {"/compare"}
        elif rel == "src/comparePages.ts":
            urls.add("/compare")
        elif rel == "vercel.json":
            for line in git("diff", "-U0", f"{base}..{head}", "--", path).splitlines():
                if line.startswith("+") and (m := re.search(r'"(?:source|destination)":\s*"(/[^"]*)"', line)):
                    if not m.group(1).startswith(("/api", "/assets")) and ":" not in m.group(1):
                        urls.add(m.group(1))
    return sorted(urls)[:MAX_URLS]


def main():
    base, head = sys.argv[1], sys.argv[2]
    urls = changed_urls(base, head)
    print(f"{len(urls)} changed URL(s) between {base[:7]}..{head[:7]}")
    for u in urls:
        print(" ", u)
    if not urls or "--dry-run" in sys.argv:
        return
    body = json.dumps({"host": SITE.split("//")[1], "key": KEY, "keyLocation": f"{SITE}/{KEY}.txt",
                       "urlList": [SITE + u for u in urls]}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print("IndexNow HTTP", r.status)


if __name__ == "__main__":
    main()
