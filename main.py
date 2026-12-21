#hossainel

import csv
import hashlib
import json
import mimetypes
import re
import time
from collections import deque
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup

HTML_EXTENSIONS = {".html", ".htm"}

ASSET_EXTENSIONS = {
    "js": {".js", ".mjs"},
    "css": {".css"},
    "images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".avif"},
    "documents": {".pdf", ".csv", ".txt", ".json", ".xml"},
    "media": {".mp4", ".webm", ".mp3", ".ogg", ".wav"},
    "fonts": {".woff", ".woff2", ".ttf", ".otf", ".eot"},
}


def normalize_url(url: str) -> str:
    """Remove URL fragments (#...) and normalize trailing slashes while preserving query strings."""
    clean, _ = urldefrag(url.strip())
    parsed = urlparse(clean)
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return parsed._replace(path=path, query=parsed.query).geturl()


def is_same_scope(
    url: str,
    allowed_domain: str,
    path_prefix: str = "/",
    include_subdomains: bool = False,
) -> bool:
    """Check whether a URL stays within allowed_domain and optional path_prefix."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False

    host = parsed.netloc.lower()
    target = allowed_domain.lower()
    host_ok = (host == target) or (include_subdomains and host.endswith(f".{target}"))
    if not host_ok:
        return False

    prefix = path_prefix if path_prefix.startswith("/") else f"/{path_prefix}"
    if prefix != "/":
        prefix_clean = prefix.rstrip("/")
        if not (parsed.path == prefix_clean or parsed.path.startswith(f"{prefix_clean}/")):
            return False

    return True


def is_html_extension(url: str) -> bool:
    """Return True if URL path explicitly ends with .html or .htm."""
    return Path(urlparse(url).path).suffix.lower() in HTML_EXTENSIONS


def classify_extension(url: str) -> str | None:
    """Return asset category name if URL path ends with a known asset extension."""
    ext = Path(urlparse(url).path).suffix.lower()
    if ext in HTML_EXTENSIONS:
        return None
    for category, exts in ASSET_EXTENSIONS.items():
        if ext in exts:
            return category
    return None


def _sanitize_segment(segment: str) -> str:
    """Sanitize a single path segment while preserving readable filenames."""
    cleaned = re.sub(r'[<>:"|?*\\]', "_", segment).strip()
    return cleaned if cleaned not in ("", ".", "..") else "_"


def build_output_path(
    url: str,
    output_dir: Path,
    preserve_structure: bool = False,
    category: str | None = None,
    default_ext: str = ".bin",
    force_ext: str | None = None,
) -> Path:
    """Resolve destination path either by mirroring source URL path or using categorized flat files."""
    parsed = urlparse(url)
    raw_path = parsed.path or "/"

    if preserve_structure:
        parts = [_sanitize_segment(seg) for seg in raw_path.split("/") if seg and seg != "."]
        if raw_path.endswith("/") or not parts:
            parts.append("index.html")

        last_part = Path(parts[-1])
        stem = last_part.stem or "index"
        ext = (
            (force_ext if force_ext.startswith(".") else f".{force_ext}")
            if force_ext
            else (last_part.suffix.lower() or default_ext)
        )

        # Preserve exact path like assets/js/main.js or contact.html; disambiguate query variants
        if parsed.query:
            q_hash = hashlib.md5(parsed.query.encode("utf-8")).hexdigest()[:6]
            parts[-1] = f"{stem}__{q_hash}{ext}"
        else:
            parts[-1] = f"{stem}{ext}"

        return output_dir.joinpath(*parts)

    # Default categorized layout (html/, js/, css/, images/, etc.)
    raw_name = Path(raw_path).name
    if not raw_name or raw_path.endswith("/"):
        raw_name = "index"

    stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(raw_name).stem)[:60] or "index"
    if force_ext:
        ext = force_ext if force_ext.startswith(".") else f".{force_ext}"
    else:
        ext = Path(raw_name).suffix.lower()
        if not ext or len(ext) > 10:
            ext = default_ext

    short_hash = hashlib.md5(url.encode("utf-8")).hexdigest()[:6]
    folder = output_dir / (category or "other")
    return folder / f"{stem}_{short_hash}{ext}"


def save_html_file(html: str, page_url: str, output_dir: Path, preserve_structure: bool = False) -> str:
    """Save exact source HTML content to disk without altering markup or links."""
    dest_path = build_output_path(
        page_url,
        output_dir=output_dir,
        preserve_structure=preserve_structure,
        category="html",
        default_ext=".html",
        force_ext=".html" if not preserve_structure else None,
    )
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    # Write source HTML as-is
    dest_path.write_text(html, encoding="utf-8", errors="replace")
    return str(dest_path)


def extract_page_and_assets(html: str, page_url: str, html_path: str) -> tuple[dict, set[str], set[str]]:
    """Return page record, candidate page links, and referenced asset URLs from HTML."""
    soup = BeautifulSoup(html, "html.parser")

    page_links: set[str] = set()
    asset_urls: set[str] = set()

    # 1. Anchor links (<a href>)
    for tag in soup.find_all("a", href=True):
        full = normalize_url(urljoin(page_url, tag["href"]))
        if is_html_extension(full) or not classify_extension(full):
            page_links.add(full)
        else:
            asset_urls.add(full)

    # 2. Frontend scripts, stylesheets, images, media, and embedded resources
    attr_targets = [
        ("script", "src"),
        ("link", "href"),
        ("img", "src"),
        ("source", "src"),
        ("video", "src"),
        ("audio", "src"),
        ("embed", "src"),
        ("object", "data"),
    ]
    for tag_name, attr in attr_targets:
        for tag in soup.find_all(tag_name, **{attr: True}):
            full = normalize_url(urljoin(page_url, tag[attr]))
            if tag_name == "link" and is_html_extension(full):
                page_links.add(full)
            elif classify_extension(full) or tag_name in ("script", "img", "video", "audio", "source"):
                asset_urls.add(full)

    # 3. Responsive image candidates (<img srcset>, <source srcset>)
    for tag in soup.find_all(["img", "source"], srcset=True):
        for candidate in tag["srcset"].split(","):
            candidate_url = candidate.strip().split(" ")[0]
            if candidate_url:
                asset_urls.add(normalize_url(urljoin(page_url, candidate_url)))

    # Remove non-content tags before extracting readable page text
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    text = " ".join(soup.get_text(separator=" ", strip=True).split())

    record = {
        "url": page_url,
        "title": title,
        "html_path": html_path,
        "text": text,
    }
    return record, page_links, asset_urls


def download_asset(
    session: requests.Session,
    asset_url: str,
    output_dir: Path,
    preserve_structure: bool = False,
    timeout: int = 15,
) -> dict | None:
    """Download a text or binary asset and return manifest metadata."""
    try:
        resp = session.get(asset_url, timeout=timeout, stream=True)
        if resp.status_code != 200:
            return None

        category = classify_extension(asset_url)
        content_type = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()

        if not category:
            if "javascript" in content_type:
                category = "js"
            elif "text/css" in content_type:
                category = "css"
            elif content_type.startswith("image/"):
                category = "images"
            elif content_type.startswith("font/"):
                category = "fonts"
            elif content_type.startswith("video/") or content_type.startswith("audio/"):
                category = "media"
            else:
                category = "other"

        guessed_ext = mimetypes.guess_extension(content_type) or ".bin"
        dest_path = build_output_path(
            asset_url,
            output_dir=output_dir,
            preserve_structure=preserve_structure,
            category=category,
            default_ext=guessed_ext,
        )
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(resp.content)

        return {
            "url": asset_url,
            "category": category,
            "content_type": content_type,
            "local_path": str(dest_path),
            "bytes": len(resp.content),
        }
    except requests.RequestException as exc:
        print(f"[ASSET SKIP] {asset_url} -> {exc}")
        return None


def crawl_domain_and_assets(
    start_url: str,
    output_dir: str = "extracted_site",
    path_prefix: str = "/",
    include_subdomains: bool = False,
    download_external_assets: bool = False,
    preserve_structure: bool = False,
    max_pages: int = 100,
    max_assets: int = 300,
    delay: float = 0.5,
    timeout: int = 15,
) -> tuple[list[dict], list[dict]]:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    start_norm = normalize_url(start_url)
    allowed_domain = urlparse(start_norm).netloc

    page_queue = deque([start_norm])
    visited_pages = {start_norm}
    downloaded_assets: dict[str, dict] = {}
    queued_assets: set[str] = set()

    pages: list[dict] = []

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; htmlExt/1.4)"
    }

    with requests.Session() as session:
        session.headers.update(headers)

        while page_queue and len(pages) < max_pages:
            current_url = page_queue.popleft()

            try:
                resp = session.get(current_url, timeout=timeout)
                content_type = resp.headers.get("Content-Type", "").lower()
                if resp.status_code != 200 or "text/html" not in content_type:
                    continue

                if not resp.encoding:
                    resp.encoding = resp.apparent_encoding or "utf-8"

                html_path = save_html_file(
                    resp.text,
                    current_url,
                    out_path,
                    preserve_structure=preserve_structure,
                )
                record, found_links, found_assets = extract_page_and_assets(resp.text, current_url, html_path)
                pages.append(record)
                print(f"[PAGE {len(pages)}/{max_pages}] {current_url} -> {html_path}")

                for link in found_links:
                    if link not in visited_pages and not classify_extension(link):
                        if is_same_scope(link, allowed_domain, path_prefix, include_subdomains):
                            visited_pages.add(link)
                            page_queue.append(link)

                for asset_url in found_assets:
                    if len(downloaded_assets) >= max_assets:
                        break
                    if asset_url in downloaded_assets or asset_url in queued_assets:
                        continue

                    asset_allowed = download_external_assets or is_same_scope(
                        asset_url,
                        allowed_domain,
                        path_prefix="/",
                        include_subdomains=include_subdomains,
                    )
                    if not asset_allowed:
                        continue

                    queued_assets.add(asset_url)
                    meta = download_asset(
                        session,
                        asset_url,
                        out_path,
                        preserve_structure=preserve_structure,
                        timeout=timeout,
                    )
                    if meta:
                        downloaded_assets[asset_url] = meta

            except requests.RequestException as exc:
                print(f"[PAGE SKIP] {current_url} -> {exc}")

            time.sleep(delay)

    return pages, list(downloaded_assets.values())


def save_outputs(pages: list[dict], assets: list[dict], output_dir: str = "extracted_site") -> None:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    with open(out_path / "pages.json", "w", encoding="utf-8") as f:
        json.dump(pages, f, ensure_ascii=False, indent=2)

    with open(out_path / "pages.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["url", "title", "html_path", "text"])
        writer.writeheader()
        writer.writerows(pages)

    with open(out_path / "assets_manifest.json", "w", encoding="utf-8") as f:
        json.dump(assets, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    START_URL = "https://domain.com/"
    PATH_PREFIX = "/"                 # Set to "/blog" for domain.com/blog/*
    INCLUDE_SUBDOMAINS = False        # Set True to allow subdomains
    DOWNLOAD_EXTERNAL_ASSETS = False  # Set True to fetch third-party CDN assets
    PRESERVE_STRUCTURE = True         # True: exact paths like index.html, contact.html, assets/js/main.js

    pages, assets = crawl_domain_and_assets(
        start_url=START_URL,
        output_dir="extracted_site",
        path_prefix=PATH_PREFIX,
        include_subdomains=INCLUDE_SUBDOMAINS,
        download_external_assets=DOWNLOAD_EXTERNAL_ASSETS,
        preserve_structure=PRESERVE_STRUCTURE,
        max_pages=50,
        max_assets=300,
        delay=0.5,
    )
    save_outputs(pages, assets, output_dir="extracted_site")
    print(f"Done. Saved {len(pages)} HTML pages and {len(assets)} assets to extracted_site/.")
