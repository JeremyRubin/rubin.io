"""After building Hugo, print pages marked publication.edition with Chromium."""

import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


chrome = os.environ.get("CHROME") or shutil.which("chromium") or (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
)
for page in Path("dist").rglob("index.html"):
    source = page.read_text()
    edition = re.search(r'<meta name="pdf-edition" content="([^"]+)">', source)
    if not edition:
        continue
    title = source.split('<h1 class="post-title">')[1].split("</h1>")[0]
    url = source.split('<link rel="canonical" href="')[1].split('"')[0]
    date = source.split('<span class="post-date">')[1].split("</span>")[0]
    pdf = Path("public/pdfs") / Path(source.split('name="citation_pdf_url" content="')[1].split('"')[0]).name
    body = source.split('<div class="post-body">')[1].split('<div class="citation">')[0].rsplit("</div>", 1)[0]
    body = body.replace('src="/public/', f'src="{Path("public").resolve().as_uri()}/')
    with TemporaryDirectory() as tmp:
        html = Path(tmp) / "essay.html"
        html.write_text(f"""<!doctype html><meta charset="utf-8">
<title>{title} — Jeremy Rubin</title>
<base href="{url}">
<style>{Path('scripts/essay.css').read_text()}</style>
<header>RUBIN.IO &nbsp; / &nbsp; ESSAYS</header>
<h1>{title}</h1>
<strong>Jeremy Rubin</strong> &nbsp; · &nbsp; {date}
<footer>PDF edition {edition[1]} &nbsp; · &nbsp; <a href="{url}">{url}</a></footer>
{body}""")
        subprocess.run([chrome, "--headless", "--disable-background-networking",
                        "--host-resolver-rules=MAP * ~NOTFOUND", f"--user-data-dir={tmp}/profile",
                        "--no-pdf-header-footer", f"--print-to-pdf={tmp}/essay.pdf",
                        html.as_uri()], check=True)
        shutil.copyfile(Path(tmp) / "essay.pdf", pdf)
        print(pdf)
