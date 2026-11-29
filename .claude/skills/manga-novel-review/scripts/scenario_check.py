#!/usr/bin/env python3
"""提出ゲート G1: 字コンテの機械チェック。

使い方: python3 scenario_check.py 字コンテ.tsv
字コンテ.tsv は、シートの B列(話者)と C列(台詞・ト書き)を、タブ区切りで貼ったもの(B5:C○○)。
ブロック見出し行は、B列が「導入/山場1/山場2/ヒキ/合計」の行。
字数の上限は目安。ブロック+10%、合計+5%までは「容認」(報告のみ)。超えたら相談。
終了コード: 要確認があれば 1。標準ライブラリのみ。機械チェックは補助、最終判断は目視。
"""
import json, os, re, sys

CAPS = {"導入": 500, "山場1": 1000, "山場2": 1000, "ヒキ": 500}
TOTAL_CAP = 3000
BLOCK_TOL, TOTAL_TOL = 0.10, 0.05
NAME_WORDS = ["コマ", "アップ", "見開き", "構図", "画面", "トーン", "吹き出し", "カラー", "モノクロ", "引きの絵", "ロング", "フェードイン", "フェードアウト", "カット割り"]
TYPO = ["死ぴ", "晞", "晚", "纕", "明前", "隔で"]
SHIJI = ["次の方", "さっき", "あのあと", "例の", "先ほどの"]
LEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "world_lexicon.json")


def main(path):
    rows = []
    for ln in open(path, encoding="utf-8").read().splitlines():
        p = ln.split("\t")
        rows.append((p[0].strip(), p[-1].strip() if len(p) > 1 else ""))
    flags = []
    block, counts, total = None, {}, 0
    last_sp, run = None, 0
    penny_q = penny_n = 0
    lex = json.load(open(LEX, encoding="utf-8"))
    for i, (sp, tx) in enumerate(rows, 1):
        if sp in CAPS:
            block = sp; counts[block] = 0; continue
        if sp == "合計":
            continue
        if not tx:
            continue
        n = len(tx)
        if block:
            counts[block] += n
        total += n
        is_line = tx.startswith("「") or tx.startswith("(")
        if is_line:
            if tx.startswith("「") and not tx.endswith("」"):
                flags.append((i, "括弧が閉じていない", tx[:30]))
            if n > 52:
                flags.append((i, f"長い台詞({n}字)。1台詞1話題か", tx[:30]))
            if sp == last_sp:
                run += 1
                if run >= 3:
                    flags.append((i, f"同じ話者が{run}行連続。反応を挟むか", tx[:30]))
            else:
                last_sp, run = sp, 1
            if sp == "ペニー":
                penny_n += 1
                if "?" in tx or "？" in tx:
                    penny_q += 1
        else:
            last_sp, run = None, 0
            if n > 62:
                flags.append((i, f"長いト書き({n}字)。説明ではなく動作か", tx[:30]))
        for w in NAME_WORDS:
            if w in tx:
                flags.append((i, f"ネーム・作画の語「{w}」(字コンテに書かない)", tx[:30]))
        for w in TYPO:
            if w in tx:
                flags.append((i, f"誤字の疑い「{w}」", tx[:30]))
        for w in SHIJI:
            if w in tx:
                flags.append((i, f"指示語「{w}」。指す先が前にあるか", tx[:30]))
        for cat, d in lex.items():
            if cat.startswith("前世語") or cat.startswith("設定"):
                continue
            for w in d["words"]:
                if w in tx:
                    flags.append((i, f"辞書:{cat}「{w}」", tx[:30]))
    for b, cap in CAPS.items():
        c = counts.get(b, 0)
        over = c - cap
        if over > cap * BLOCK_TOL:
            flags.append((0, f"字数:{b}={c}字(目安{cap}、{over:+d}字=+{over*100//cap}%)。+10%超。相談", ""))
        elif over > 0:
            print(f"[容認] {b}={c}字(目安{cap}、{over:+d}字)。許容内(報告のみ)")
    over = total - TOTAL_CAP
    if over > TOTAL_CAP * TOTAL_TOL:
        flags.append((0, f"字数:合計={total}字(目安{TOTAL_CAP}、{over:+d}字)。+5%超。相談", ""))
    elif over > 0:
        print(f"[容認] 合計={total}字(目安{TOTAL_CAP}、{over:+d}字)。許容内(報告のみ)")
    if penny_n >= 5 and penny_q * 100 // penny_n >= 40:
        flags.append((0, f"ペニーの台詞の{penny_q}/{penny_n}が質問。質問マシンになっていないか", ""))
    for i, msg, ex in flags:
        print(f"  行{i}: {msg}  {ex}" if i else f"  {msg}")
    print(f"字数: {counts} 合計{total}")
    print(f"要確認 {len(flags)} 件。(機械チェックは補助。最終判断は目視)")
    return 1 if flags else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(2)
    sys.exit(main(sys.argv[1]))
