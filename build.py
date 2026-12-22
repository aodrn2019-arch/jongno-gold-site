#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""종로금은방 금거래소 수원영통점 — 정적 사이트 빌드

하는 일은 세 가지뿐입니다.

1) 공통 헤더·푸터·콜바 삽입
   각 페이지 HTML 에 아래처럼 한 줄만 적어 두면,
       <!-- #include header -->
   partials/header.html 내용이 그 자리에 들어갑니다.
   두 번째 실행부터는 이미 들어간 블록을 새 내용으로 갈아 끼웁니다.
   (partials 안의 {{ROOT}} 는 페이지 깊이에 맞춰 '' 또는 '../' 로 바뀝니다.)

2) 금시세 값 주입 (단일 소스 prices.json)
   시세 숫자와 기준일은 prices.json 한 곳에만 적습니다.
   페이지의 값 자리에는  <!-- #price 24k_1don_buy -->  같은 표시를 두고,
   이 스크립트가 그 자리의 값을 매번 다시 계산해 채웁니다.
   표시는 채운 뒤에도 그대로 남으므로 다음 실행에서도 같은 자리를 찾아 갱신합니다.
   구조화 데이터(JSON-LD)의 숫자처럼 주석을 둘 수 없는 자리는 아래 PRICE_RULES 에
   문장·필드 모양으로 적어 두고 같은 값으로 맞춥니다.
   네이버 플레이스 평점·리뷰 수(prices.json 의 reviews 블록)도 같은 방식으로
   페이지의  <!-- #review total -->  같은 표시 자리에 채웁니다.

3) sitemap.xml 생성
   아래 PAGES 목록에 한 줄 추가하면 사이트맵에 함께 들어갑니다.

사용법:
    python3 build.py

페이지를 새로 만들 때는 기존 페이지를 복사한 뒤
<head>·본문·제목만 바꾸고, 마지막에 이 스크립트를 한 번 돌리면 됩니다.
"""

from __future__ import annotations

import datetime as dt
import json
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


# ── 금시세 단일 소스: prices.json → 페이지 값 주입 ────────────────────
# 시세 값은 prices.json 한 곳에만 있습니다. 페이지의 숫자 자리에는
#     <!-- #price 24k_1don_buy -->619,000
# 처럼 표시를 두고, 이 스크립트가 표시 뒤의 숫자만 골라 오늘 값으로 바꿉니다.
# 표시는 지워지지 않으므로 다음 실행에서도 같은 자리를 다시 찾습니다.

PRICE_FILE = ROOT / "prices.json"

PRICE_MARK = re.compile(r"<!--\s*#price\s+(?P<key>[a-z0-9_]+)\s*-->")

# 값의 모양. 표시 뒤에서 '이 모양'만 골라 바꾸므로 '원' 같은 단위는 그대로 남습니다.
VALUE_SHAPE = {
    "num": r"\d{1,3}(?:,\d{3})+",                  # 619,000
    "date_kr": r"\d{4}년 \d{1,2}월 \d{1,2}일",     # 2026년 12월 16일
    "date_dot": r"\d{4}\. \d{1,2}\. \d{1,2}",     # 2026. 12. 16
    "rating": r"\d{1,2}\.\d{1,2}",                 # 4.95
    "date_dot_compact": r"\d{4}\.\d{1,2}\.\d{1,2}",  # 2026.12.16
}

# 규칙 안에서 쓸 수 있는 모양: {키} 는 화면 모양(619,000),
# {키:plain} 은 구조화 데이터용 숫자만(619000).
PLAIN = "plain"

# 주석을 둘 수 없는 자리(JSON-LD 의 숫자·문장, aria-label 같은 속성값)용 규칙.
# {키} 자리에 그 값을 끼워 넣습니다. 기대 매치 수가 다르면 빌드를 멈추므로,
# 문장이나 구조화 데이터 모양이 바뀌면 조용히 틀리지 않고 바로 드러납니다.
PRICE_RULES: list[tuple[str, str, int]] = [
    # ── 홈
    ("index.html", 'aria-label="{date_kr} 오늘의 금시세"', 1),
    ("index.html", "이 페이지의 시세는 {date_kr} 기준이며", 1),
    ("index.html",
     "{date_kr} 기준 순금 1돈은 매입 {24k_1don_buy}원, 판매 {24k_1don_sell}원(부가세 별도)입니다.", 1),
    ("index.html", '"price": "{24k_1don_buy:plain}"', 1),
    ("index.html", '"minPrice": "{14k_1don_buy:plain}"', 1),
    ("index.html", '"maxPrice": "{18k_1don_buy:plain}"', 1),
    # ── 시세 페이지
    ("gold-price/index.html",
     "{date_kr} 기준 순금 24K 1돈(3.75g), 18K, 14K, 치금의 매입가와 판매가.", 1),
    ("gold-price/index.html",
     "{date_kr} 기준 순금 1돈은 매입 {24k_1don_buy}원, 판매 {24k_1don_sell}원(부가세 별도)입니다.", 1),
    # ── 선물 페이지 (골드바 구조화 데이터 가격 = 순금 1돈 판매가)
    ("gold-gift/index.html", '"price": "{24k_1don_sell:plain}"', 1),
    ("gold-gift/index.html",
     "{date_kr} 기준 순금 24K 1돈(3.75g) 매입가는 {24k_1don_buy}원, 판매가는 {24k_1don_sell}원(부가세 별도)입니다.", 1),
    # ── 돌반지 페이지 (돌반지 1돈 가격 = 순금 1돈 판매가, price·priceSpecification.price·minPrice)
    ("dolbanji/index.html", '"price": "{24k_1don_sell:plain}"', 2),
    ("dolbanji/index.html", '"minPrice": "{24k_1don_sell:plain}"', 1),
    # ── 순금 주얼리 페이지 (목걸이·팔찌·반지·귀걸이 4종의 1돈 기준 판매가)
    ("gold-jewelry/index.html", '"price": "{24k_1don_sell:plain}"', 4),
    # ── 홈 초안(index-short) — 승인 전 보관본
    ("index-short.html",
     "{date_kr} 기준, 순금 24K 1돈(3.75g) 매입가는 {24k_1don_buy}원이고 판매가는 {24k_1don_sell}원입니다.", 1),
    # ── AI 크롤러용 요약 파일(순수 텍스트라 주석 표시를 둘 수 없다)
    ("llms.txt", "## 오늘의 시세 ({date_kr} 기준, 1돈 = 3.75g)", 1),
    ("llms.txt", "이 문서의 시세는 {date_kr} 기준이며", 1),
    ("llms.txt",
     ": 순금 24K 골드바 1돈 {goldbar_1don_buy}원, 순금 반지 {ring_1don_buy}원, "
     "순금 목걸이·팔찌 {necklace_1don_buy}원, 18K {18k_1don_buy}원, 14K {14k_1don_buy}원", 1),
    ("llms.txt", "- 판매가(손님이 사실 때): 순금 1돈 {24k_1don_sell}원", 1),
    ("llms.txt",
     "{date_kr} 기준 순금 1돈은 매입 {24k_1don_buy}원, 판매 {24k_1don_sell}원(부가세 별도)입니다.", 1),
]

# 페이지 HTML 은 아니지만 시세 숫자를 쓰는 글 파일
PRICE_TEXT_FILES = ["llms.txt"]


REVIEW_MARK = re.compile(r"<!--\s*#review\s+(?P<key>[a-z0-9_]+)\s*-->")


class ReviewSource:
    """prices.json 의 reviews 블록을 '표시 키 → 화면에 적을 글자' 로 바꿔 둔다."""

    def __init__(self, data: dict) -> None:
        block = data.get("reviews")
        if not isinstance(block, dict):
            sys.exit("prices.json 에 reviews 블록이 없습니다.")
        try:
            d = dt.date.fromisoformat(str(block["date"]).strip())
            rating = str(block["rating"]).strip()
            total = int(block["total"])
            visitor = int(block["visitor"])
        except (KeyError, ValueError, TypeError) as exc:
            sys.exit(f"prices.json reviews 형식이 잘못되었습니다: {exc}")
        if not re.fullmatch(r"\d{1,2}\.\d{1,2}", rating):
            sys.exit(f"prices.json reviews.rating 형식이 잘못되었습니다: {rating!r}")
        if total < 0 or visitor < 0:
            sys.exit("prices.json reviews 의 리뷰 수는 0 이상이어야 합니다.")
        self.date = d
        self.values = {"total": total, "visitor": visitor}
        self.text = {
            "total": f"{total:,}",
            "visitor": f"{visitor:,}",
            "rating": rating,
            "date_dot_compact": f"{d.year}.{d.month}.{d.day}",
            "date_dot": f"{d.year}. {d.month}. {d.day}",
        }
        self.shape = {
            "total": "num",
            "visitor": "num",
            "rating": "rating",
            "date_dot_compact": "date_dot_compact",
            "date_dot": "date_dot",
        }

    def value(self, key: str, where: str = "") -> tuple[str, str]:
        if key not in self.text:
            sys.exit(f"prices.json reviews 에 없는 키입니다: '{key}'  ({where})")
        return self.text[key], self.shape[key]


class PriceSource:
    """prices.json 을 읽어 '표시 키 → 화면에 적을 글자' 로 바꿔 둔다."""

    def __init__(self, data: dict) -> None:
        try:
            self.date = dt.date.fromisoformat(str(data["date"]).strip())
            prices = {k: int(v) for k, v in data["prices"].items()}
            missing = [k for k in ("24k_1don_buy", "24k_1don_sell", "goldbar_1don_buy",
                                   "ring_1don_buy", "necklace_1don_buy", "18k_1don_buy",
                                   "14k_1don_buy") if k not in prices]
            if missing:
                raise KeyError(", ".join(missing))
        except (KeyError, ValueError, TypeError) as exc:
            sys.exit(f"prices.json 형식이 잘못되었습니다: {exc}")
        self.values: dict[str, int] = dict(prices)
        buy = prices["24k_1don_buy"]
        if buy % 2:
            print(f"  경고  24k_1don_buy({buy:,})가 홀수라 반돈은 내림 계산합니다")
        self.values["24k_half_don_buy"] = buy // 2
        self.values["24k_2don_buy"] = buy * 2
        d = self.date
        self.text: dict[str, str] = {k: f"{v:,}" for k, v in self.values.items()}
        self.text["date_kr"] = f"{d.year}년 {d.month}월 {d.day}일"
        self.text["date_dot"] = f"{d.year}. {d.month}. {d.day}"
        self.shape: dict[str, str] = {k: "num" for k in self.values}
        self.shape["date_kr"] = "date_kr"
        self.shape["date_dot"] = "date_dot"

    def value(self, key: str, where: str = "") -> tuple[str, str]:
        if key not in self.text:
            sys.exit(f"prices.json 에 없는 시세 키입니다: '{key}'  ({where})")
        return self.text[key], self.shape[key]


def load_price_source() -> tuple[PriceSource, ReviewSource]:
    if not PRICE_FILE.is_file():
        sys.exit("prices.json 이 없습니다.")
    try:
        data = json.loads(PRICE_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.exit(f"prices.json 을 읽을 수 없습니다: {exc}")
    return PriceSource(data), ReviewSource(data)


def fill_marks(html: str, src, where: str, mark: re.Pattern[str] = PRICE_MARK) -> tuple[str, set[str]]:
    """<!-- #price 키 --> · <!-- #review 키 --> 표시 뒤의 값을 오늘 값으로 바꾼다. 표시는 그대로 둔다."""
    out: list[str] = []
    pos = 0
    used: set[str] = set()
    for m in mark.finditer(html):
        line_no = html.count("\n", 0, m.start()) + 1
        text, shape = src.value(m.group("key"), f"{where}:{line_no}행")
        out.append(html[pos:m.end()])
        out.append(text)
        rest = html[m.end():]
        mm = re.match(VALUE_SHAPE[shape], rest)
        pos = m.end() + (mm.end() if mm else 0)
        used.add(m.group("key"))
    out.append(html[pos:])
    return "".join(out), used


def _tpl_pieces(tpl: str) -> list[str]:
    return re.split(r"(\{[a-z0-9_]+(?::plain)?\})", tpl)


def _slot(piece: str) -> tuple[str, bool]:
    """'{24k_1don_buy}' → ('24k_1don_buy', False), '{24k_1don_buy:plain}' → (…, True)"""
    body = piece[1:-1]
    if body.endswith(":" + PLAIN):
        return body[: -len(PLAIN) - 1], True
    return body, False


def _tpl_regex(tpl: str, src: PriceSource) -> re.Pattern[str]:
    parts = []
    for piece in _tpl_pieces(tpl):
        if piece.startswith("{") and piece.endswith("}"):
            key, plain = _slot(piece)
            parts.append(r"(?:\d+)" if plain else "(?:%s)" % VALUE_SHAPE[src.value(key)[1]])
        else:
            parts.append(re.escape(piece))
    return re.compile("".join(parts))


def _tpl_text(tpl: str, src: PriceSource) -> str:
    out = []
    for piece in _tpl_pieces(tpl):
        if piece.startswith("{") and piece.endswith("}"):
            key, plain = _slot(piece)
            out.append(str(src.values[key]) if plain else src.value(key)[0])
        else:
            out.append(piece)
    return "".join(out)


def fill_rules(rel: str, html: str, src: PriceSource) -> tuple[str, set[str]]:
    used: set[str] = set()
    for target, tpl, expected in PRICE_RULES:
        if target != rel:
            continue
        rx = _tpl_regex(tpl, src)
        found = len(rx.findall(html))
        if found != expected:
            sys.exit(
                f"시세 규칙 불일치 — {rel}\n"
                f"  규칙: {tpl!r}\n"
                f"  기대 {expected}곳, 실제 {found}곳.\n"
                f"  문장이나 구조화 데이터를 고쳤다면 build.py 의 PRICE_RULES 를 함께 맞춰 주세요."
            )
        html = rx.sub(lambda _m: _tpl_text(tpl, src), html)
        used |= {_slot(p)[0] for p in _tpl_pieces(tpl) if p.startswith("{")}
    return html, used


def lint_unmanaged(rel: str, html: str, src: PriceSource) -> None:
    """마커·규칙 밖에 오늘 시세와 같은 숫자가 남아 있으면 알린다."""
    probe = html
    for target, tpl, _n in PRICE_RULES:
        if target == rel:
            probe = _tpl_regex(tpl, src).sub("", probe)
    probe = re.sub(
        r"<!--\s*#price\s+[a-z0-9_]+\s*-->(?:%s)?" % "|".join(VALUE_SHAPE.values()),
        "", probe,
    )
    for key in src.values:
        num = src.text[key]
        if num == "0":
            continue
        for m in re.finditer(r"(?<![\d,])%s(?![\d,])" % re.escape(num), probe):
            line = probe.count("\n", 0, m.start()) + 1
            print(f"  주의  {rel}  {key}({num}) 값이 마커 없이 남아 있습니다 ({line}행 근처)")


def lint_reviews(rel: str, html: str, src: ReviewSource) -> None:
    """마커 밖에 오늘 리뷰 숫자(총 리뷰·방문자 리뷰)가 남아 있으면 알린다."""
    probe = re.sub(
        r"<!--\s*#review\s+[a-z0-9_]+\s*-->(?:%s)?" % "|".join(VALUE_SHAPE.values()),
        "", html,
    )
    for key in ("total", "visitor"):
        num = src.text[key]
        for m in re.finditer(r"(?<![\d,])%s(?![\d,])" % re.escape(num), probe):
            line = probe.count("\n", 0, m.start()) + 1
            print(f"  주의  {rel}  reviews.{key}({num}) 값이 마커 없이 남아 있습니다 ({line}행 근처)")


def build_prices() -> None:
    src, review = load_price_source()
    d = src.date
    print(f"  prices.json  기준일 {d.year}-{d.month:02d}-{d.day:02d} · 값 {len(src.values)}종")
    rd = review.date
    print(f"  prices.json reviews  기준일 {rd.year}-{rd.month:02d}-{rd.day:02d} · "
          f"리뷰 {review.text['total']} · 방문자 {review.text['visitor']} · 평점 {review.text['rating']}")

    # partials 안의 표시도 키가 올바른지 확인하고, 값도 오늘 값으로 맞춰 둔다.
    # (페이지에 들어간 뒤에도 fill_marks 가 한 번 더 채우지만, 부품 파일 자체가
    #  옛 숫자를 들고 있으면 헷갈리므로 같이 갱신한다.)
    if PARTIAL_DIR.is_dir():
        for part in sorted(PARTIAL_DIR.glob("*.html")):
            raw = part.read_text(encoding="utf-8")
            filled, _used = fill_marks(raw, src, f"partials/{part.name}")
            filled, _rused = fill_marks(filled, review, f"partials/{part.name}", REVIEW_MARK)
            if filled != raw:
                part.write_text(filled, encoding="utf-8")
                print(f"  갱신  partials/{part.name}")

    total = 0
    targets = pages_on_disk() + [ROOT / rel for rel in PRICE_TEXT_FILES if (ROOT / rel).is_file()]
    for page in targets:
        rel = str(page.relative_to(ROOT))
        html = original = page.read_text(encoding="utf-8")
        html, marks = fill_marks(html, src, rel)
        html, rules = fill_rules(rel, html, src)
        html, review_marks = fill_marks(html, review, rel, REVIEW_MARK)
        lint_unmanaged(rel, html, src)
        lint_reviews(rel, html, review)
        if html != original:
            page.write_text(html, encoding="utf-8")
            bits = []
            if marks | rules:
                bits.append(f"시세 값 {len(marks | rules)}종")
            if review_marks:
                bits.append(f"리뷰 값 {len(review_marks)}종")
            print(f"  갱신  {rel}  ({' · '.join(bits)})")
            total += 1
    if not total:
        print("  시세 값 변경 없음")


def main() -> None:
    print("빌드 시작")
    partials = load_partials()
    print(f"  partials: {', '.join(partials)}")
    build_pages(partials)
    build_prices()
    stamp_date_modified()
    build_llms_full()
    build_sitemap()
    print("완료")


if __name__ == "__main__":
    main()
