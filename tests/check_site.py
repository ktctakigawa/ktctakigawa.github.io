"""Run with python3 tests/check_site.py. No network or build step needed."""
from argparse import ArgumentParser
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

SITE = Path(__file__).resolve().parents[1] / "apps"
MOUNT = "/apps-website/"
APPS = ("tekuteku", "keytone")
LANDING = "keytone/index.html"
GUIDES = {f"keytone/{slug}/index.html" for slug in (
    "key-change", "vocal-range", "recommended-key", "vocal-separation",
    "harmony", "loop", "speed", "key-memo", "voice-analysis", "auto-key", "external", "phrase",
)}
SITEMAP = "keytone/sitemap.xml"
LEGACY_STORE = "https://apps.apple.com/jp/app/keytone-route/id6849438029?uo=4"
STORE = LEGACY_STORE + "&pt=129601480&ct=kt-web&mt=8"
TEKUTEKU_STORE = "https://apps.apple.com/jp/app/id6821873700?pt=129601480&ct=tt-web&mt=8"
CAMPAIGN = "assets/campaign.js"
SHORTCUT = "kt/index.html"
SHORTCUT_TARGET = "../keytone/?src=tiktok"


def public_url(name):
    return "https://ktctakigawa.github.io" + MOUNT + name.removesuffix("index.html")


class Page(HTMLParser):
    def __init__(self, path, keytone):
        super().__init__()
        self.path = path
        self.keytone = keytone
        self.ids = set()
        self.refs = []
        self.tags = []
        self.in_head = False
        self.capture = None
        self.titles = []
        self.graphs = []
        self.meta = {}
        self.canonicals = []
        self.h1_count = 0
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs.copy()))
        if "id" in attrs:
            assert attrs["id"] not in self.ids, (self.path, "duplicate id", attrs["id"])
            self.ids.add(attrs["id"])
        if tag == "img":
            assert "alt" in attrs, (self.path, "missing alt")
            if self.keytone:
                for dimension in ("width", "height"):
                    assert re.fullmatch(r"[1-9][0-9]*", attrs.get(dimension, "")), (self.path, dimension)
        if self.keytone:
            if tag == "head":
                self.in_head = True
            if tag == "h1":
                self.h1_count += 1
            if self.in_head and tag == "title":
                self.capture = self.titles
                self.capture.append("")
            if tag == "script" and attrs.get("type") == "application/ld+json":
                self.capture = self.graphs
                self.capture.append("")
            if self.in_head and tag == "meta":
                key = "description" if attrs.get("name") == "description" else attrs.get("property")
                if key in ("description", "og:title", "og:description", "og:url", "og:image"):
                    assert key not in self.meta, (self.path, "duplicate metadata", key)
                    self.meta[key] = attrs.get("content", "").strip()
            if self.in_head and tag == "link" and attrs.get("rel") == "canonical":
                # Only this href can be absolute. Check its exact value below.
                self.canonicals.append(attrs.pop("href", None))
        for attr in ("href", "src", "data-image"):
            if attr in attrs:
                self.refs.append((tag, attr, attrs[attr]))

    def handle_data(self, data):
        if self.capture is not None:
            self.capture[-1] += data

    def handle_endtag(self, tag):
        if tag in ("title", "script"):
            self.capture = None
        if tag == "head":
            self.in_head = False


def check_keytone(site, pages, files, links):
    assert GUIDES <= pages.keys(), ("missing guides", GUIDES - pages.keys())
    assert GUIDES <= links[LANDING], ("missing guide links", GUIDES - links[LANDING])
    images = {public_url(p) for p in files if p.startswith("keytone/assets/") and p.endswith(".png")}
    titles, descriptions = set(), set()
    for name in GUIDES | {LANDING}:
        page = pages[name]
        if name in GUIDES:
            assert LANDING in links[name], (name, "missing Keytone link")
            assert links[name] & (GUIDES - {name}), (name, "missing related guide")
        store = STORE if CAMPAIGN in files else LEGACY_STORE
        assert ("a", "href", store) in page.refs, (name, "missing Keytone download")
        assert page.h1_count == 1, (name, "expected one h1")
        assert len(page.titles) == 1, (name, "expected one title")
        title = page.titles[0].strip()
        description = page.meta.get("description")
        assert title and title not in titles, (name, "missing or duplicate title")
        assert description and description not in descriptions, (name, "missing or duplicate description")
        titles.add(title)
        descriptions.add(description)
        url = public_url(name)
        assert page.canonicals == [url], (name, "canonical")
        assert page.meta.get("og:url") == url, (name, "og:url")
        assert page.meta.get("og:title") == title, (name, "og:title")
        assert page.meta.get("og:description") == description, (name, "og:description")
        assert page.meta.get("og:image") in images, (name, "og:image")
        assert len(page.graphs) == 1, (name, "expected one JSON-LD graph")
        graph = {node["@type"]: node for node in json.loads(page.graphs[0])["@graph"]}
        assert graph["WebPage"]["url"] == url, (name, "WebPage")
        assert graph["BreadcrumbList"]["itemListElement"][-1]["item"] == url, (name, "BreadcrumbList")

    namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    root = ElementTree.parse(site / SITEMAP).getroot()
    assert root.tag == namespace + "urlset", SITEMAP
    locations = [loc.text for loc in root.findall(f"{namespace}url/{namespace}loc")]
    expected = GUIDES | {LANDING, "keytone/privacy/index.html", "keytone/support/index.html", "keytone/terms/index.html"}
    assert sorted(locations) == sorted(map(public_url, expected)), (SITEMAP, "unexpected URLs")


def check_shortcut(page):
    # Only this static entry page is exempt from the normal catalog and campaign checks.
    assert page.refs == [("a", "href", SHORTCUT_TARGET)], (SHORTCUT, "fallback")
    allowed = {
        "html": {"lang"}, "head": set(), "body": set(), "title": set(), "p": set(),
        "meta": {"charset", "name", "content", "http-equiv"}, "a": {"href"},
    }
    for tag, attrs in page.tags:
        assert tag in allowed and attrs.keys() <= allowed[tag], (SHORTCUT, "unexpected markup", tag)
    meta = [attrs for tag, attrs in page.tags if tag == "meta"]
    assert meta == [
        {"charset": "utf-8"},
        {"name": "viewport", "content": "width=device-width,initial-scale=1"},
        {"name": "robots", "content": "noindex"},
        {"name": "referrer", "content": "no-referrer"},
        {"http-equiv": "refresh", "content": f"0; url={SHORTCUT_TARGET}"},
    ], (SHORTCUT, "redirect metadata")


def check(site=SITE, *, allow_legacy=False):
    files = {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}
    # A release of another app may retain the published pre-guide Keytone site.
    legacy = allow_legacy and not (GUIDES & files) and SITEMAP not in files
    pages = {name: Page(site / name, not legacy and (name == LANDING or name in GUIDES))
             for name in files if name.endswith(".html")}
    assert ".nojekyll" in files
    assert "index.html" in pages
    for app in APPS:
        for subpath in ("index.html", "support/index.html", "privacy/index.html", "assets/icon.png"):
            assert f"{app}/{subpath}" in files, (app, subpath)
    assert "keytone/terms/index.html" in pages
    if SHORTCUT in pages:
        check_shortcut(pages[SHORTCUT])
    else:
        assert allow_legacy, "missing TikTok shortcut"

    # A partial release can also check the pre-campaign live tree.
    if not allow_legacy or CAMPAIGN in files:
        assert CAMPAIGN in files, "missing campaign script"
        for name, page in pages.items():
            if name == SHORTCUT:
                continue  # Fixed destination and no script have already been checked.
            scripts = [urljoin(MOUNT + name, value) for tag, attr, value in page.refs
                       if tag == "script" and attr == "src"]
            assert scripts.count(MOUNT + CAMPAIGN) == 1, (name, "campaign script")
            stores = [value for tag, attr, value in page.refs
                      if tag == "a" and attr == "href" and urlsplit(value).hostname == "apps.apple.com"]
            if name in {"index.html", "tekuteku/index.html"}:
                assert stores, (name, "missing download")
            expected = TEKUTEKU_STORE if name.startswith("tekuteku/") else STORE
            assert all(value == expected for value in stores), (name, "unexpected campaign", stores)

    links = {name: set() for name in pages}
    for name, page in pages.items():
        for tag, attr, value in page.refs:
            url = urlsplit(value)
            if url.scheme or url.netloc:
                assert tag == "a" and url.scheme in ("https", "mailto"), (name, value)
                continue
            target = urlsplit(urljoin(MOUNT + name, value))
            assert target.path.startswith(MOUNT), (name, value, "escapes project path")
            path = unquote(target.path[len(MOUNT):])
            if not path or path.endswith("/"):
                path += "index.html"
            assert path in files, (name, value, "missing file")
            if tag != "a" and name == "index.html":
                assert path.startswith("assets/"), (name, "use a catalog asset", path)
            if target.fragment:
                assert unquote(target.fragment) in pages[path].ids, (name, value, "missing anchor")
            if tag == "a" and attr == "href" and path in pages:
                links[name].add(path)
        if name not in {"index.html", SHORTCUT}:
            assert "index.html" in links[name], (name, "no link back to catalog")
    assert set(pages) - GUIDES - {"index.html", SHORTCUT} <= links["index.html"], "missing catalog links"
    if not legacy:
        check_keytone(site, pages, files, links)

    for path in site.rglob("*.css"):
        for ref in re.findall(r"""url\(\s*['"]?([^)'"]+)""", path.read_text(encoding="utf-8")):
            target = (path.parent / ref).resolve()
            assert target.is_relative_to(site) and target.is_file(), (path, ref)
    for path in site.rglob("*.svg"):
        ElementTree.parse(path)
    references = sum(len(p.refs) + len(p.canonicals) for p in pages.values())
    print(f"{len(pages)} pages, {references} references OK")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Site checks require Python assertions.")
    parser = ArgumentParser()
    parser.add_argument("site", type=Path, nargs="?", default=SITE)
    parser.add_argument("--allow-legacy-keytone", action="store_true")
    args = parser.parse_args()
    check(args.site.resolve(), allow_legacy=args.allow_legacy_keytone)
