#!/usr/bin/env python3
"""小説の下書きをGemini APIに書かせ、機械チェックして、結果を保存する。

流れ: 指示書 → Gemini(創作)→ 機械チェック → 不合格なら指摘を返して書き直し(最大3回)→ 保存。
Claudeは、保存された結果(report.txt と draft_*.md)を読んで、設定との照合(査読)をする。
投稿は、この仕組みにはない。カクヨム・小説家になろうへは、毎回、人が貼る。

使い方:
    python3 -I run_novel.py ep03 [--model gemini-4-hydrogen] [--max-tries 3] [--dry-run]
キー: 環境変数 GEMINI_API_KEY があれば使う。無ければ、ダミー値を送る
(環境の「ネットワークのシークレット」に保存されたキーが、通信のときに自動で付く)。
キーをファイルやログに書かない。標準ライブラリのみ。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

HEAD_RE = re.compile(r"^第三話　祈りは、本日から有料です（(前編|後編)）\s*$", re.M)
BANNED = ["一日16時間", "手付金", "行く当てのなかった", "会食", "二か月分", "半日分", "日当", "見事だった", "買い取る", "専属"]
LIMITS = {"前編": (2600, 0.10), "後編": (3100, 0.10)}  # 目安字数と許容(+10%)


def call_gemini(model, messages):
    key = os.environ.get("GEMINI_API_KEY", "dummy-key-replaced-by-proxy")
    body = json.dumps({"model": model, "messages": messages}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def split_body_memo(text):
    """出力は「(1)小説本文 (2)メモ (3)字数」の順。本文だけを取り出す(メモは別に保存する)。"""
    m = re.search(r"^[（(]\s*2\s*[）)]\s*メモ", text, re.M)
    body, memo = (text[:m.start()], text[m.start():]) if m else (text, "")
    body = re.sub(r"^[（(]\s*1\s*[）)]\s*小説本文\s*\n", "", body.lstrip(), count=1)
    return body.strip() + "\n", memo


def split_parts(text):
    ms = list(HEAD_RE.finditer(text))
    parts = {}
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        parts[m.group(1)] = text[m.end():end]
    return ms, parts


def count_chars(s):
    return len(re.sub(r"\s", "", s))


def hard_checks(text, scenario_path, workdir):
    """直させる対象(機械で白黒が付くもの)。"""
    problems = []
    ms, parts = split_parts(text)
    if len(ms) != 2 or set(parts) != {"前編", "後編"}:
        problems.append("見出しが「第三話　祈りは、本日から有料です（前編）」「…（後編）」の2つだけになっていません。")
    for b in BANNED:
        if b in text:
            problems.append("使ってはいけない言葉が入っています: " + b)
    for name, (target, tol) in LIMITS.items():
        if name in parts:
            n = count_chars(parts[name])
            if n > target * (1 + tol) * 1.0:
                problems.append("%s が長すぎます(%d字。目安%d字の+10%%まで)。台詞は削らず、地の文を締めてください。" % (name, n, target))
    total = sum(count_chars(p) for p in parts.values())
    dots = text.count("……")
    if total and dots * 1000 / total > 5:
        problems.append("「……」が多すぎます(%d回。1,000字あたり5回以下)。" % dots)
    p = os.path.join(workdir, "draft_check.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "sync_check.py"), scenario_path, p],
                       capture_output=True, text=True)
    if r.returncode != 0:
        problems.append("台詞が字コンテと一致しません。字コンテの台詞と一字一句同じにしてください。照合の結果:\n" + r.stdout[-2500:])
    return problems, r.stdout


def soft_report(workdir):
    """人(Claude)が見て判断するもの。自動では直させない。"""
    p = os.path.join(workdir, "draft_check.md")
    r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "gate_check.py"), p],
                       capture_output=True, text=True)
    return r.stdout[-6000:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ep")
    ap.add_argument("--model", default="gemini-4-hydrogen")
    ap.add_argument("--max-tries", type=int, default=3)
    ap.add_argument("--out", default=None, help="出力先(既定: ./out/<ep>)")
    ap.add_argument("--dry-run", action="store_true", help="APIを呼ばず、材料の確認だけ")
    a = ap.parse_args()
    d = os.path.join(HERE, a.ep)
    inst = open(os.path.join(d, "instruction.txt"), encoding="utf-8").read()
    scen = os.path.join(d, "scenario.tsv")
    out = a.out or os.path.join(os.getcwd(), "out", a.ep)
    os.makedirs(out, exist_ok=True)
    print("材料: 指示書 %d字 / 台詞一覧 %d行 / モデル %s" % (len(inst), sum(1 for _ in open(scen, encoding="utf-8")), a.model))
    if a.dry_run:
        return 0
    messages = [{"role": "user", "content": inst}]
    report = []
    for n in range(1, a.max_tries + 1):
        raw = call_gemini(a.model, messages)
        draft, memo = split_body_memo(raw)
        with open(os.path.join(out, "draft_%d.md" % n), "w", encoding="utf-8") as f:
            f.write(draft)
        with open(os.path.join(out, "memo_%d.txt" % n), "w", encoding="utf-8") as f:
            f.write(memo)
        problems, sync_out = hard_checks(draft, scen, out)
        report.append("--- %d回目: 要直し %d件 ---" % (n, len(problems)) + "".join("\n・" + p for p in problems))
        if not problems:
            report.append("合格(機械チェック)。下の「要確認」は、人が見て判断する。\n" + soft_report(out))
            break
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "次の点だけを直して、前編・後編の全文を、見出しから書き直してください。"
                      "台詞は字コンテと一字一句同じにすること。ほかは変えないこと。\n" + "\n".join("・" + p for p in problems)}]
    else:
        report.append("上限(%d回)まで直しても不合格。ここで止めます。人に聞いてください。" % a.max_tries)
    with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(report))
    print("\n".join(report)[-3000:])
    return 0


if __name__ == "__main__":
    sys.exit(main())
