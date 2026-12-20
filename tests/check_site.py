"""Run with python3 tests/check_site.py. No network or build step needed."""
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

SITE = Path(__file__).resolve().parents[1] / "apps"
MOUNT = "/apps-website/"
APPS = ("tekuteku", "keytone")


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.ids = set()
        self.refs = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            assert attrs["id"] not in self.ids, (self.path, "duplicate id", attrs["id"])
            self.ids.add(attrs["id"])
        if tag == "img":
            assert "alt" in attrs, (self.path, "missing alt")
        for attr in ("href", "src", "data-image"):
            if attr in attrs:
                self.refs.append((tag, attr, attrs[attr]))


def check(site=SITE):
    pages = {p.relative_to(site).as_posix(): Page(p) for p in site.rglob("*.html")}
    files = {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}
    assert ".nojekyll" in files
    assert "index.html" in pages
    for app in APPS:
        for subpath in ("index.html", "support/index.html", "privacy/index.html", "assets/icon.png"):
            assert f"{app}/{subpath}" in files, (app, subpath)
    assert "keytone/terms/index.html" in pages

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
            if tag == "a" and path in pages:
                links[name].add(path)
        if name != "index.html":
            assert "index.html" in links[name], (name, "no link back to catalog")
    assert set(pages) - {"index.html"} <= links["index.html"], "missing catalog links"

    for path in site.rglob("*.css"):
        for ref in re.findall(r"""url\(\s*['"]?([^)'"]+)""", path.read_text(encoding="utf-8")):
            target = (path.parent / ref).resolve()
            assert target.is_relative_to(site) and target.is_file(), (path, ref)
    for path in site.rglob("*.svg"):
        ElementTree.parse(path)
    print(f"{len(pages)} pages, {sum(len(p.refs) for p in pages.values())} references OK")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Site checks require Python assertions.")
    check(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else SITE)
