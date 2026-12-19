"""Check the publication directory and optionally compare a prior sitemap."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
import json
import sys
from xml.etree import ElementTree


def sitemap(path):
    locations = [node.text for node in ElementTree.parse(path).findall("{*}url/{*}loc")]
    if not locations or len(set(locations)) != len(locations):
        sys.exit(f"{path} is empty or contains duplicate URLs")
    return set(locations)


def route(path):
    if path.name == "index.html":
        return path.as_posix().removesuffix("index.html")
    # GitHub Pages serves /poap/timepieces from timepieces.html.
    if path.suffix == ".html":
        return path.with_suffix("").as_posix()
    return path.as_posix()


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = set()
        self.anchors = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("href", "src", "poster"):
                self.targets.add(value or "")
            if name in ("id", "name"):
                self.anchors.add(value)


def check_links(root, base):
    # Use exact filenames even when the build host ignores case.
    paths = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    pages = {}
    for path in paths:
        if path.endswith(".html"):
            page = Links()
            page.feed((root / path).read_text())
            page.close()
            pages[path] = page

    broken = []
    for source, page in pages.items():
        for target in page.targets:
            url = urlsplit(urljoin(base + source, target))
            if url.scheme not in ("http", "https") or url.hostname != urlsplit(base).hostname:
                continue
            path = unquote(url.path).lstrip("/")
            candidates = [path, path + ".html", path.rstrip("/") + "/index.html" if path else "index.html"]
            dest = next((item for item in candidates if item in paths), None)
            if not target or not dest or (
                url.fragment and dest in pages and unquote(url.fragment) not in pages[dest].anchors
            ):
                broken.append(f"{source} -> {target!r}")
    if broken:
        sys.exit("Broken local references\n" + "\n".join(sorted(broken)))


def check(root, previous=None):
    base = "https://" + (root / "CNAME").read_text().strip() + "/"
    check_links(root, base)
    urls = sitemap(root / "sitemap.xml")
    files = {
        base + route(path.relative_to(root))
        for path in root.rglob("*")
        if path.suffix in (".html", ".pdf") and path != root / "404.html"
    }
    if urls != files:
        sys.exit(f"Sitemap and generated paths disagree\n{sorted(urls ^ files)}")
    if previous:
        missing = sitemap(previous) - urls
        if missing:
            sys.exit(f"Previously published URLs missing\n{sorted(missing)}")

    # Both Atom endpoints identify the same articles, one with relative IDs.
    def ids(name):
        entries = ElementTree.parse(root / name).findall("{*}entry")
        return [entry.findtext("{*}id") for entry in entries]

    posts = ids("atom.xml")
    if not posts or ids("feed.xml") != [base.rstrip("/") + post for post in posts[:10]]:
        sys.exit("Atom feeds disagree on the latest posts")
    index = json.loads((root / "index.json").read_text())
    indexed = {entry["url"].rstrip("/") for entry in index}
    if len(indexed) != len(index) or not set(posts) <= indexed:
        sys.exit("Search index has duplicate URLs or missing posts")

    print(f"Checked {len(urls)} sitemap URLs, {len(posts)} Atom entries and {len(index)} search entries")


if __name__ == "__main__":
    check(Path(sys.argv[1]), *sys.argv[2:])
