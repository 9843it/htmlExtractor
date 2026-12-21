# htmlExtractor

HTML, page content, and static asset (`JS`, `CSS`, images, fonts, documents, media) extraction of a website scoped strictly to `[domain.com/](https://domain.com/)*` for frontend inspection, UI/UX auditing, design-system analysis, or local archiving.

## PIP Requirements Command

```bash
pip install requests beautifulsoup4

```

## Run Command

```bash
python main.py

```

## Project Layout & Output Structure

When `python domain_extractor.py` runs, it writes structured datasets, saved HTML pages, and categorized asset folders into `extracted_site/` (or your chosen `output_dir`).

With `PRESERVE_STRUCTURE = False` (categorized folders + collision-safe hashes):

```text
extracted_site/
├── pages.json            # Full extracted page records (URL, title, html_path, cleaned text)
├── pages.csv             # Tabular page summary (URL, title, html_path, cleaned text)
├── assets_manifest.json  # Mapping from source asset URL to local path, category, MIME type, size
├── html/                 # Saved raw HTML pages (.html)
├── js/                   # JavaScript files (.js, .mjs)
├── css/                  # Stylesheets (.css)
├── images/               # Raster & vector images (.png, .jpg, .jpeg, .gif, .webp, .svg, .ico, .avif)
├── fonts/                # Web fonts (.woff, .woff2, .ttf, .otf, .eot)
├── documents/            # Documents & data files (.pdf, .csv, .txt, .json, .xml)
├── media/                # Audio & video files (.mp4, .webm, .mp3, .ogg, .wav)
└── other/                # Unclassified or Content-Type-inferred files

```

With `PRESERVE_STRUCTURE = True` (mirrors exact source paths such as `index.html`, `contact.html`, `assets/js/main.js`, plus `pages.json`, `pages.csv`, and `assets_manifest.json`):

```text
extracted_site/
├── pages.json
├── pages.csv
├── assets_manifest.json
├── index.html
├── contact.html
└── assets/
    └── js/
        └── main.js

```

## Python Script (`main.py`) Summary

* **Modules:** `csv`, `hashlib`, `json`, `mimetypes`, `re`, `time`, `collections.deque`, `pathlib.Path`, `urllib.parse` (`urljoin`, `urlparse`, `urldefrag`), `requests`, `bs4.BeautifulSoup`
* **Functions:** `normalize_url`, `is_same_scope`, `is_html_extension`, `classify_extension`, `build_output_path`, `save_html_file`, `extract_page_and_assets`, `download_asset`, `crawl_domain_and_assets`, `save_outputs`

## Key Guardrails & Tips

* **Strict domain lock:** `host != allowed_domain.lower()` blocks external links and sibling subdomains. If you want `sub.domain.com` too, set `INCLUDE_SUBDOMAINS = True` (which checks `host == target or host.endswith(f".{target}")`).
* **Path scoping:** Set `PATH_PREFIX = "/guides"` if `[domain.com/](https://domain.com/)*` in your case means a specific section rather than the whole site.
* **Asset scope vs. CDN assets:** By default (`DOWNLOAD_EXTERNAL_ASSETS = False`), only assets on `domain.com` (or permitted subdomains) are downloaded. Enable `DOWNLOAD_EXTERNAL_ASSETS = True` when a frontend relies on external CDNs for fonts, icons, or scripts while still keeping HTML page crawling restricted to `[domain.com/](https://domain.com/)*`.
* **Source HTML & path preservation:** `.html` and `.htm` links are crawled as pages and saved untouched without rewriting markup. Set `PRESERVE_STRUCTURE = True` to mirror source paths (`index.html`, `contact.html`, `assets/js/main.js`), or keep `False` for categorized folders with collision-safe 6-character hashes (`safe_filename_from_url()` / `build_output_path()`).
* **JavaScript-heavy sites:** `requests` + `BeautifulSoup` only sees server-rendered HTML and static attributes (`src`, `href`, `srcset`). For React/Vue/SPA apps or CSS `url(...)` assets inside stylesheets, add a CSS parser pass or switch to **Playwright**.
* **Respect site rules:** Check `[https://domain.com/robots.txt](https://domain.com/robots.txt)` and terms of service before scraping, and keep `DELAY_SECONDS` reasonable so you do not overload the server.
