#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""종로금은방 금거래소 수원영통점 — 정적 사이트 빌드

하는 일은 두 가지뿐입니다.

1) 공통 헤더·푸터·콜바 삽입
   각 페이지 HTML 에 아래처럼 한 줄만 적어 두면,
       <!-- #include header -->
   partials/header.html 내용이 그 자리에 들어갑니다.
   두 번째 실행부터는 이미 들어간 블록을 새 내용으로 갈아 끼웁니다.
   (partials 안의 {{ROOT}} 는 페이지 깊이에 맞춰 '' 또는 '../' 로 바뀝니다.)

2) sitemap.xml 생성
   아래 PAGES 목록에 한 줄 추가하면 사이트맵에 함께 들어갑니다.

사용법:
    python3 build.py

페이지를 새로 만들 때는 기존 페이지를 복사한 뒤
<head>·본문·제목만 바꾸고, 마지막에 이 스크립트를 한 번 돌리면 됩니다.
"""

from __future__ import annotations

import datetime as dt
import pathlib
import re
import subprocess
import sys
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent
SITE = "https://jongno-gold.com/"
PARTIAL_DIR = ROOT / "partials"

# ── 사이트맵에 넣을 페이지 ───────────────────────────────────────────
# (파일 경로, changefreq, priority)
# 하위 페이지가 확정되면 여기에 예: ("goldbar/index.html", "monthly", 0.8)
PAGES: list[tuple[str, str, float]] = [
    ("index.html", "daily", 1.0),
    ("gold-price/index.html", "daily", 0.9),
    ("gold-buy/index.html", "monthly", 0.9),
    ("global-gold/index.html", "weekly", 0.7),
    ("dolbanji/index.html", "monthly", 0.9),
    ("gold-jewelry/index.html", "monthly", 0.8),
    ("gold-gift/index.html", "monthly", 0.8),
    ("14k-18k/index.html", "monthly", 0.8),
    ("couple-ring/index.html", "monthly", 0.8),
    ("wedding-diamond/index.html", "monthly", 0.6),
    ("about/index.html", "monthly", 0.7),
    ("visit/index.html", "monthly", 0.7),
]

# 헤더/푸터를 넣지 않고 건너뛸 폴더 (템플릿·백업·미리보기)
SKIP_DIRS = {"partials", "pending-faq", "preview", ".git", "assets"}

INCLUDE_MARK = re.compile(r"<!--\s*#include\s+(?P<name>[\w-]+)\s*-->")


def load_partials() -> dict[str, str]:
    if not PARTIAL_DIR.is_dir():
        sys.exit("partials/ 폴더가 없습니다.")
    return {
        p.stem: p.read_text(encoding="utf-8")
        for p in sorted(PARTIAL_DIR.glob("*.html"))
    }


def depth_of(page: pathlib.Path) -> int:
    """index.html → 0, goldbar/index.html → 1"""
    return len(page.relative_to(ROOT).parts) - 1


def inject(html: str, name: str, frag: str) -> tuple[str, bool]:
    begin = f"<!-- #include {name}:begin -->"
    end = f"<!-- #include {name}:end -->"
    block = f"{begin}\n{frag.rstrip()}\n{end}"
    block_pat = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.S)
    if block_pat.search(html):
        return block_pat.sub(lambda _m: block, html, count=1), True
    mark = re.compile(r"<!--\s*#include\s+" + re.escape(name) + r"\s*-->")
    if mark.search(html):
        return mark.sub(lambda _m: block, html, count=1), True
    return html, False


def pages_on_disk() -> list[pathlib.Path]:
    found = []
    # 루트의 *.html (index.html, 초안 페이지) + 하위 폴더의 index.html
    candidates = sorted(ROOT.glob("*.html")) + sorted(ROOT.rglob("*/index.html"))
    for path in candidates:
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        found.append(path)
    return found


def build_pages(partials: dict[str, str]) -> None:
    for page in pages_on_disk():
        html = original = page.read_text(encoding="utf-8")
        root = "../" * depth_of(page)
        used = []
        for name, frag in partials.items():
            # 페이지에 실제로 적혀 있는 include 만 처리
            has = INCLUDE_MARK.search(html) is not None or f"#include {name}:begin" in html
            if not has:
                continue
            html, ok = inject(html, name, frag.replace("{{ROOT}}", root))
            if ok:
                used.append(name)
        if html != original:
            page.write_text(html, encoding="utf-8")
            print(f"  갱신  {page.relative_to(ROOT)}  ({', '.join(used)})")


def build_sitemap() -> None:
    today = dt.date.today().isoformat()
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for rel, freq, prio in PAGES:
        loc = SITE if rel == "index.html" else SITE + rel.replace("index.html", "")
        lines += ["  <url>",
                  f"    <loc>{loc}</loc>",
                  f"    <lastmod>{today}</lastmod>",
                  f"    <changefreq>{freq}</changefreq>",
                  f"    <priority>{prio:.1f}</priority>",
                  "  </url>"]
    lines.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  갱신  sitemap.xml  ({len(PAGES)}개 URL)")


# ── GEO 자동화: dateModified 자동 기입 + llms-full.txt 생성 ─────────
DATE_MOD_RE = re.compile(r'"dateModified":\s*"([^"]*)"')


def _norm_date(text: str) -> str:
    """dateModified 값만 지운 사본 — '내용만 바뀌었나' 비교용."""
    return DATE_MOD_RE.sub('"dateModified": "X"', text)


def git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), *args],
                             capture_output=True, text=True, check=True)
        return out.stdout
    except Exception:
        return None


def last_modified(path: pathlib.Path) -> str:
    """페이지 내용이 마지막으로 바뀐 날짜(YYYY-MM-DD).

    지금 파일이 마지막 커밋과 다르면(=이번에 고친 것) 오늘,
    같으면 dateModified 만 바뀐 커밋은 건너뛰고 실제 내용이 바뀐 커밋 날짜.
    """
    today = dt.date.today().isoformat()
    rel = str(path.relative_to(ROOT))
    head = git("show", f"HEAD:{rel}")
    if head is None:
        return today
    if _norm_date(head) != _norm_date(path.read_text(encoding="utf-8")):
        return today
    rows = [ln.split() for ln in (git("log", "--format=%H %cs", "--", rel) or "").splitlines() if ln.strip()]
    blobs: list[tuple[str, str]] = []          # (날짜, 정규화 본문) — 최신순
    for sha, date in rows[:30]:
        blob = git("show", f"{sha}:{rel}")
        if blob is not None:
            blobs.append((date, _norm_date(blob)))
    for i in range(len(blobs) - 1):
        if blobs[i][1] != blobs[i + 1][1]:
            return blobs[i][0]
    return blobs[-1][0] if blobs else today


def stamp_date_modified() -> None:
    """12페이지 페이지 노드(#page)의 dateModified 를 실제 수정일로 맞춘다."""
    changed = 0
    for rel, _freq, _prio in PAGES:
        path = ROOT / rel
        html = path.read_text(encoding="utf-8")
        date = last_modified(path)
        url = SITE if rel == "index.html" else SITE + rel.replace("index.html", "")
        for anchor in ('"@id": "#page"', f'"@id": "{url}#page"'):
            pos = html.find(anchor)
            if pos < 0:
                continue
            end = min(len(html), pos + 1600)
            seg = html[pos:end]
            m = DATE_MOD_RE.search(seg)
            if m:
                if m.group(1) != date:
                    html = html[:pos] + DATE_MOD_RE.sub(f'"dateModified": "{date}"', seg, count=1) + html[end:]
                    changed += 1
                    print(f"  갱신  {rel}  dateModified {m.group(1)} → {date}")
            else:
                lm = re.search(r'\n([ ]*)"inLanguage": "ko-KR",\n', seg)
                if lm:
                    ins = f'\n{lm.group(1)}"dateModified": "{date}",'
                    html = html[:pos] + seg[:lm.end() - 1] + ins + seg[lm.end() - 1:] + html[end:]
                    changed += 1
                    print(f"  추가  {rel}  dateModified {date}")
            break
        path.write_text(html, encoding="utf-8")
    if not changed:
        print("  dateModified 변경 없음")


class _MainText(HTMLParser):
    """<main> 안의 본문만 마크다운 비슷한 텍스트로 뽑는다."""

    SKIP = {"script", "style", "svg", "noscript", "template", "form", "nav", "header", "footer", "button"}
    HEAD = {"h1": "### ", "h2": "### ", "h3": "#### ", "h4": "##### ", "h5": "##### ", "h6": "##### "}
    BLOCK = {"p", "div", "section", "article", "blockquote", "dl", "dt", "dd", "tr", "table", "ul", "ol", "figure"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.depth = 0
        self.lines: list[str] = []
        self.buf: list[str] = []
        self.prefix = ""

    def _flush(self) -> None:
        text = " ".join("".join(self.buf).split())
        if text:
            self.lines.append(self.prefix + text)
        self.buf = []
        self.prefix = ""

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
            return
        if tag == "main":
            self.depth += 1
            return
        if not self.depth or self.skip:
            return
        if tag == "br":
            self.buf.append(" ")
        elif tag in self.HEAD:
            self._flush()
            self.prefix = self.HEAD[tag]
        elif tag == "li":
            self._flush()
            self.prefix = "- "
        elif tag in ("td", "th"):
            self._flush()
            self.prefix = "| "
        elif tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if tag == "main":
            self._flush()
            self.depth = max(0, self.depth - 1)
            return
        if tag in self.HEAD or tag in self.BLOCK or tag in ("li", "td", "th"):
            self._flush()

    def handle_data(self, data):
        if self.depth and not self.skip:
            # 태그로 끊긴 조각이 붙어 버리지 않게 한 칸 띄운다 ("30년+" + "영통 한자리")
            if self.buf and data and not data[0].isspace() and not self.buf[-1][-1:].isspace():
                self.buf.append(" ")
            self.buf.append(data)

    def text(self) -> str:
        self._flush()
        return "\n".join(self.lines)


def build_llms_full() -> None:
    """12페이지 <main> 본문을 모아 llms-full.txt 를 만든다."""
    parts = [
        "# 종로금은방 금거래소 수원영통점 — 전체 본문",
        "",
        "> jongno-gold.com 12페이지 본문 전문입니다. 요약본은 https://jongno-gold.com/llms.txt",
        "> 매장: 경기 수원시 영통구 반달로7번길 16 e폴리스 113호 · 전화 0507-1375-1079 · 영통역 1번 출구 도보 3분~5분",
        "",
    ]
    for rel, _freq, _prio in PAGES:
        html = (ROOT / rel).read_text(encoding="utf-8")
        url = SITE if rel == "index.html" else SITE + rel.replace("index.html", "")
        m = re.search(r"<title>(.*?)</title>", html, re.S)
        title = " ".join(m.group(1).split()) if m else rel
        parser = _MainText()
        parser.feed(html)
        parts += ["---", "", f"## {title}", "", f"URL: {url}", "", parser.text(), ""]
    out = "\n".join(parts).rstrip() + "\n"
    (ROOT / "llms-full.txt").write_text(out, encoding="utf-8")
    print(f"  갱신  llms-full.txt  ({len(out):,}자 / 12페이지)")


def main() -> None:
    print("빌드 시작")
    partials = load_partials()
    print(f"  partials: {', '.join(partials)}")
    build_pages(partials)
    stamp_date_modified()
    build_llms_full()
    build_sitemap()
    print("완료")


if __name__ == "__main__":
    main()
