#!/usr/bin/env python3
"""提出ゲート G5: 字コンテと小説の台詞が一致しているかを照合する。

第1話では、字コンテと小説のあいだで台詞が少しずつずれ、直した行・直していない行が混ざった。
台詞は字コンテで確定し、小説では変えない。ずれは、小説を直す前に字コンテを直す。

使い方:
    python3 sync_check.py 字コンテ.tsv 小説.md
字コンテ.tsv は、シートの B列(話者)と C列(台詞・ト書き)を、タブ区切りで貼ったもの。
(シートの B5:C110 をコピーして貼ればよい。2列でなければ、最後の列を台詞として読む)
終了コード: ずれがあれば 1。標準ライブラリのみ。
"""
import difflib
import re
import sys

PAIRS = {"!": "！", "?": "？", "(": "（", ")": "）"}


def norm(s):
    s = s.strip()
    s = s.replace(" ", "").replace("　", "")
    for a, b in PAIRS.items():
        s = s.replace(a, b)
    s = s.replace("…", "…")
    s = re.sub(r"^[「（]|[」）]$", "", s)
    return s


def read_scenario(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for ln in f:
            cells = ln.rstrip("\n").split("\t")
            text = cells[-1].strip() if cells else ""
            if text.startswith("「") or text.startswith("("):
                out.append(norm(text))
    return out


def read_novel(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for ln in f:
            s = ln.strip().strip("　")
            if s.startswith("「") or s.startswith("("):
                out.append(norm(s))
    return out


def best(target, pool):
    m = difflib.get_close_matches(target, pool, n=1, cutoff=0.5)
    return m[0] if m else ""


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    sc = read_scenario(sys.argv[1])
    nv = read_novel(sys.argv[2])
    only_sc = [d for d in sc if d not in nv]
    only_nv = [d for d in nv if d not in sc]
    print(f"字コンテの台詞 {len(sc)} / 小説の台詞 {len(nv)}")
    bad = 0
    if only_sc:
        print(f"\n[ずれ] 字コンテにあって小説と一致しない台詞 ({len(only_sc)}件)")
        for d in only_sc:
            b = best(d, nv)
            print(f"  字コンテ: {d}")
            if b:
                print(f"  小説    : {b}")
        bad = 1
    if only_nv:
        print(f"\n[ずれ] 小説にあって字コンテにない台詞 ({len(only_nv)}件)")
        for d in only_nv:
            b = best(d, sc)
            print(f"  小説    : {d}")
            if b:
                print(f"  字コンテ: {b}")
        bad = 1
    if not bad:
        print("[ok] 台詞は一致しています")
    else:
        print("\n→ 台詞は字コンテが正本。小説側を直す前に、字コンテを直すこと。意図した差は、台帳に理由を書く")
    return bad


if __name__ == "__main__":
    sys.exit(main())
