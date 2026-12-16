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
import sys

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


def main() -> None:
    print("빌드 시작")
    partials = load_partials()
    print(f"  partials: {', '.join(partials)}")
    build_pages(partials)
    build_sitemap()
    print("완료")


if __name__ == "__main__":
    main()
