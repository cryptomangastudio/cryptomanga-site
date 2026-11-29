#!/usr/bin/env python3
"""提出ゲート G4: 小説本文(md/txt)の機械チェック。

第1話(小説 v1〜v29、台帳153件)で、ユーザーと外部AIに繰り返し指摘された癖を、
提出前に機械で拾う。指摘は「要確認」であり、自動で直すものではない。
使い方:
    python3 gate_check.py 小説.md [--names ゼニア,ペニー,サンクス] [--lexicon world_lexicon.json]
終了コード: 要確認があれば 1、なければ 0。
標準ライブラリのみ。
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_LEXICON = os.path.join(HERE, "world_lexicon.json")


def load_text(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    # 先頭の「第◯話」見出しと、◇の区切りは本文から外す
    return [ln for ln in lines]


def is_dialogue(ln):
    return ln.lstrip("　 ").startswith("「") or ln.lstrip("　 ").startswith("(")


def narration_sentences(lines):
    out = []
    for i, ln in enumerate(lines, 1):
        s = ln.strip("　 ")
        if not s or s == "◇" or is_dialogue(ln) or s.startswith("第") and "話" in s[:6]:
            continue
        for sent in re.split(r"(?<=[。！？])", s):
            sent = sent.strip()
            if sent:
                out.append((i, sent))
    return out


def count_chars(lines):
    body = "".join(ln.strip("　 ") for ln in lines)
    return len(re.sub(r"\s", "", body))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--names", default="ゼニア,ペニー,サンクス")
    ap.add_argument("--lexicon", default=DEFAULT_LEXICON)
    args = ap.parse_args()

    lines = load_text(args.path)
    names = [n for n in args.names.split(",") if n]
    total = count_chars(lines)
    narr = narration_sentences(lines)
    flags = []  # (区分, 行, 抜粋, 見る点)

    seen = set()

    def add(kind, ln, text, note):
        key = (kind, ln, text[:60], note)
        if key in seen:
            return
        seen.add(key)
        flags.append((kind, ln, text[:60], note))

    # 1 解説語尾(心の中・状況を地の文で説明している)
    for i, s in narr:
        if re.search(r"(のだ|のだろう|のである|ことだろう|というものだ|という皮肉)[。]?$", s):
            add("1 解説語尾", i, s, "感情・状況を説明していないか。動作か事実に落とす")

    # 2 先回りの弁明(読者のツッコミを恐れて、理由を先に説明している)
    for i, s in narr:
        if re.search(r"(誰も|だれも|誰一人).{0,14}(ない|いない|しない)[。]$", s) or re.search(
            r"(からだ|ためだ|せいだ|わけだ)[。]$", s
        ):
            add("2 先回り弁明", i, s, "設定の穴を先に塞いでいないか。描写だけで伝わるなら削る")

    # 3 履歴書紹介(登場時に年齢・外見を一息で並べる)
    for i, s in narr:
        if re.search(r"(\d+|[二三四五六七八九]十)代の|\d+歳の|[二三四五六七八九]十歳の", s) and re.search(
            r"(白髪|髪|目|声|背|痩せ|太|上品|柔らか|婦人|老人|青年)", s
        ):
            add("3 履歴書紹介", i, s, "登場時のスペック紹介になっていないか。動作に溶かす")

    # 4 主語直後の読点
    pat = r"^(" + "|".join(map(re.escape, names)) + r")は、"
    n4 = [(i, s) for i, s in narr if re.search(pat, s)]
    if len(n4) > 4:
        for i, s in n4[:6]:
            add("4 主語直後の読点", i, s, f"全{len(n4)}件。半分以下に。一息で読める文は読点を打たない")

    # 5 「……」の密度
    dots = sum(ln.count("……") for ln in lines)
    per1000 = dots / max(total, 1) * 1000
    if per1000 > 5.0:
        add("5 「……」多用", 0, f"{dots}回 ({per1000:.1f}/1000字)", "5以下が目安。日常会話の言いよどみを間引く")

    # 6 短文の連打
    run = []
    for i, s in narr:
        if len(re.sub("[。！？]", "", s)) <= 8:
            run.append((i, s))
        else:
            run = []
        if len(run) == 3:
            add("6 短文の連打", run[0][0], "/".join(x[1] for x in run), "感動を演出する体言止めの連発になっていないか")
    shorts = sum(1 for _, s in narr if len(re.sub("[。！？]", "", s)) <= 8)
    if shorts / max(len(narr), 1) > 0.12:
        add("6 短文の連打", 0, f"短文 {shorts}/{len(narr)}文", "日常パートは前後とつなぐ。ここぞの場面だけ際立たせる")

    # 7 近接する定番表現(同じ慣用句が近くに2回)
    cliche = [
        "息をのむ", "息を呑む", "息を詰め", "唇を噛", "ぽかぽか", "ひくり", "びくり", "じわり",
        "胸が締め付け", "胸が痛", "目を見張", "言葉を失", "頬が緩", "背筋が伸", "ごくり", "ぎゅっと",
    ]
    text_all = "\n".join(lines)
    for c in cliche:
        idx = [m.start() for m in re.finditer(re.escape(c), text_all)]
        for a, b in zip(idx, idx[1:]):
            if b - a < 1500:
                ln = text_all[:a].count("\n") + 1
                add("7 近接重複", ln, c, "同じ言い回しが近くに2回。片方を変えるか削る")
                break

    # 8 長すぎる台詞(説明台詞の疑い)
    for i, ln in enumerate(lines, 1):
        s = ln.strip("　 ")
        if s.startswith("「") and len(s) > 70:
            add("8 長い台詞", i, s, "70字超。説明が台詞に流れていないか。分割して相手の反応を挟む")

    # 9 一文の読点が多い
    for i, s in narr:
        if s.count("、") >= 5:
            add("9 読点だらけの長文", i, s, "読点5つ以上。切るか、読点を減らす")

    # 10 世界観辞書
    try:
        with open(args.lexicon, encoding="utf-8") as f:
            lex = json.load(f)
    except FileNotFoundError:
        lex = {}
    for cat, spec in lex.items():
        words = spec.get("words", [])
        note = spec.get("note", "")
        for w in words:
            for i, ln in enumerate(lines, 1):
                if w in ln:
                    j = ln.find(w)
                    near = ln.strip("　 ")[max(0, j - 12): j + 18]
                    add(f"10 辞書:{cat}", i, f"…{near}…  ← 「{w}」", note)

    # 出力
    print(f"== {args.path}  ({total}字, 地の文 {len(narr)}文)")
    if not flags:
        print("  [ok] 要確認なし")
        return 0
    kinds = {}
    for k, ln, t, n in flags:
        kinds.setdefault(k, []).append((ln, t, n))
    for k in sorted(kinds):
        items = kinds[k]
        print(f"\n[要確認] {k}  ({len(items)}件)")
        for ln, t, n in items[:12]:
            loc = f"L{ln}" if ln else "全体"
            print(f"  {loc}: {t}")
        print(f"    → {items[0][2]}")
        if len(items) > 12:
            print(f"    …ほか{len(items) - 12}件")
    print(f"\n要確認 {len(kinds)} 区分 / {len(flags)} 件。(機械チェックは補助。最終判断は目視)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
