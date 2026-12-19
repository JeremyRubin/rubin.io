"""Check the publication directory and optionally compare a prior sitemap."""

from pathlib import Path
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


def check(root, previous=None):
    base = "https://" + (root / "CNAME").read_text().strip() + "/"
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
