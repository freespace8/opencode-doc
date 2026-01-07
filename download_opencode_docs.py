#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as to_markdown


SITEMAP_URL = "https://opencode.ai/sitemap.xml"
DOCS_PREFIX = "https://opencode.ai/docs"


@dataclass(frozen=True)
class DocPage:
    url: str
    out_path: Path


def _norm_docs_url(url: str) -> str:
    url = url.strip()
    if url.endswith("/") and url != f"{DOCS_PREFIX}/":
        url = url[:-1]
    return url


def _url_to_out_path(url: str) -> Path:
    parsed = urlparse(url)
    if not parsed.path.startswith("/docs"):
        raise ValueError(f"not a docs url: {url}")
    slug = parsed.path[len("/docs") :].strip("/")
    if not slug:
        return Path("docs") / "Intro.md"
    return Path("docs") / Path(slug)  # keep nested dirs


def list_docs_pages(session: requests.Session) -> list[DocPage]:
    resp = session.get(SITEMAP_URL, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "xml")
    pages: list[DocPage] = []
    for loc in soup.find_all("loc"):
        url = _norm_docs_url(loc.get_text())
        if not url.startswith(DOCS_PREFIX):
            continue
        if url.endswith(".xml"):
            continue
        out = _url_to_out_path(url).with_suffix(".md")
        pages.append(DocPage(url=url, out_path=out))

    seen: set[str] = set()
    uniq: list[DocPage] = []
    for page in pages:
        if page.url in seen:
            continue
        seen.add(page.url)
        uniq.append(page)
    return uniq


def _strip_noise(soup: BeautifulSoup) -> None:
    for tag in soup.select(
        "script,style,noscript,header,footer,nav,aside,svg,template,button"
    ):
        tag.decompose()


def _pick_content_root(soup: BeautifulSoup):
    for selector in ("main", "article"):
        node = soup.select_one(selector)
        if node:
            return node
    return soup.body or soup


def _fix_links(markdown: str, page_url: str) -> str:
    current_out = _url_to_out_path(page_url).with_suffix(".md")
    current_dir = current_out.parent

    def repl(match: re.Match[str]) -> str:
        text = match.group(1)
        href = match.group(2)
        if href.startswith("mailto:") or href.startswith("tel:"):
            return match.group(0)

        target_url = None
        if href.startswith("/docs"):
            target_url = DOCS_PREFIX + href[len("/docs") :]
        elif href.startswith(DOCS_PREFIX):
            target_url = href

        if not target_url:
            return match.group(0)

        anchor = ""
        if "#" in target_url:
            target_url, anchor = target_url.split("#", 1)
            anchor = "#" + anchor

        target_url = _norm_docs_url(target_url)
        try:
            target_out = _url_to_out_path(target_url).with_suffix(".md")
        except ValueError:
            return match.group(0)

        rel = target_out.relative_to("docs")
        rel_from_current = (Path("docs") / rel).resolve().relative_to(
            (Path.cwd() / current_dir).resolve()
        )
        return f"[{text}]({rel_from_current.as_posix()}{anchor})"

    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", repl, markdown)


def _format_fenced_code_blocks(markdown: str) -> str:
    lines = markdown.splitlines()
    out: list[str] = []
    in_fence = False
    fence_lang = ""
    fence_buf: list[str] = []

    def flush_fence() -> None:
        nonlocal in_fence, fence_lang, fence_buf
        body = "\n".join(fence_buf).strip("\n")
        lang = fence_lang.strip().lower()

        formatted_lines: list[str] | None = None
        if lang in {"", "json", "jsonc"}:
            try:
                parsed = json.loads(body)
                formatted = json.dumps(parsed, ensure_ascii=False, indent=2)
                formatted_lines = formatted.splitlines()
                lang = "json"
            except Exception:  # noqa: BLE001
                formatted_lines = None

        if formatted_lines is None:
            out.append(f"```{fence_lang}".rstrip())
            out.extend(fence_buf)
            out.append("```")
        else:
            out.append(f"```{lang}".rstrip())
            out.extend(formatted_lines)
            out.append("```")

        in_fence = False
        fence_lang = ""
        fence_buf = []

    for line in lines:
        if not in_fence:
            m = re.match(r"^```(.*)$", line)
            if m:
                in_fence = True
                fence_lang = m.group(1).strip()
                fence_buf = []
            else:
                out.append(line)
            continue

        if line.strip() == "```":
            flush_fence()
        else:
            fence_buf.append(line)

    if in_fence:
        out.append(f"```{fence_lang}".rstrip())
        out.extend(fence_buf)

    return "\n".join(out).rstrip() + "\n"


def fetch_as_markdown(session: requests.Session, url: str) -> tuple[str, str]:
    resp = session.get(url, timeout=30)
    resp.raise_for_status()
    html = resp.text
    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.get_text().strip() if soup.title else url).split("|", 1)[0].strip()

    _strip_noise(soup)
    root = _pick_content_root(soup)
    markdown = to_markdown(str(root), heading_style="ATX")
    markdown = re.sub(r"\n{3,}", "\n\n", markdown).strip() + "\n"
    markdown = _fix_links(markdown, url)
    markdown = _format_fenced_code_blocks(markdown)
    return title, markdown


def write_index(pages: Iterable[DocPage], titles: dict[str, str]) -> None:
    lines = ["# OpenCode Docs Index", ""]
    for page in pages:
        title = titles.get(page.url, page.url)
        rel = page.out_path.relative_to("docs").as_posix()
        lines.append(f"- [{title}]({rel})")
    lines.append("")
    (Path("docs") / "Index.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str]) -> int:
    out_root = Path("docs")
    out_root.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "opencode-doc-downloader/1.0 (+https://opencode.ai/docs/)"
        }
    )

    pages = list_docs_pages(session)
    titles: dict[str, str] = {}
    failures: list[str] = []

    for i, page in enumerate(pages, start=1):
        try:
            title, md = fetch_as_markdown(session, page.url)
            titles[page.url] = title
            page.out_path.parent.mkdir(parents=True, exist_ok=True)
            page.out_path.write_text(md, encoding="utf-8")
            print(f"[{i}/{len(pages)}] {page.url} -> {page.out_path}")
        except Exception as e:  # noqa: BLE001
            failures.append(f"{page.url}: {e}")
            print(f"[{i}/{len(pages)}] FAIL {page.url}: {e}", file=sys.stderr)

    write_index(pages, titles)

    if failures:
        print("\nFailures:", file=sys.stderr)
        for f in failures:
            print(f"- {f}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
