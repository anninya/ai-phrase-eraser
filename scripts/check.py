#!/usr/bin/env python3
"""未調整AIの言い回しチェッカー。

文を受け取り、AI語・ほっこり語・型（〜係、〜側、文末の〜そう、「」で括る等）を
検出して、分類と人間語への言い換え候補を出す。Python標準ライブラリのみ。

使い方:
  python3 scripts/check.py "チェックしたい文"
  echo "チェックしたい文" | python3 scripts/check.py
  python3 scripts/check.py --json "チェックしたい文"
  python3 scripts/check.py --file draft.txt

終了コード: 検出なし=0、検出あり=1、エラー=2
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_WORDS = Path(__file__).resolve().parent.parent / "data" / "words.json"


def load_entries(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    entries = []
    for e in data.get("entries", []):
        entries.append(
            {
                "word": e["word"],
                "category": e.get("category", ""),
                "priority": e.get("priority", 9),
                "patterns": [re.compile(p) for p in e.get("patterns", [])],
                "pass_if": [re.compile(p) for p in e.get("pass_if", [])],
                "meaning": e.get("meaning", ""),
                "suggestions": e.get("suggestions", []),
            }
        )
    return entries


def context(text, start, end, width=14):
    s = max(0, start - width)
    e = min(len(text), end + width)
    return text[s:e].replace("\n", " ")


def check(text, entries):
    findings = []
    for entry in entries:
        # pass_if に当たる範囲を先に集める。その範囲と重なる検出は通す。
        pass_spans = []
        for pat in entry["pass_if"]:
            for m in pat.finditer(text):
                pass_spans.append((m.start(), m.end()))
        for pat in entry["patterns"]:
            for m in pat.finditer(text):
                if any(m.start() < pe and ps < m.end() for ps, pe in pass_spans):
                    continue
                findings.append(
                    {
                        "word": entry["word"],
                        "category": entry["category"],
                        "priority": entry["priority"],
                        "matched": m.group(0),
                        "start": m.start(),
                        "end": m.end(),
                        "context": context(text, m.start(), m.end()),
                        "meaning": entry["meaning"],
                        "suggestions": entry["suggestions"],
                    }
                )
    # 同じ箇所・同じ語の重複を除く（置く と 置いとく のような重なりは両方残す）
    seen = set()
    unique = []
    for f in findings:
        key = (f["word"], f["start"], f["end"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    unique.sort(key=lambda f: (f["priority"], f["start"]))
    return unique


def print_human(text, findings):
    if not findings:
        print("検出なし。そのまま出してよい。")
        return
    print(f"検出 {len(findings)} 件（優先度順）")
    for i, f in enumerate(findings, 1):
        print()
        print(f"{i}. [{f['category']}] {f['word']} … 「{f['matched']}」")
        print(f"   文脈: …{f['context']}…")
        if f["meaning"]:
            print(f"   意味: {f['meaning']}")
        for s in f["suggestions"]:
            print(f"   言い換え: {s}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="未調整AIの言い回しチェッカー")
    parser.add_argument("text", nargs="*", help="チェックする文。省略時は標準入力から読む")
    parser.add_argument("--json", action="store_true", help="結果をJSONで出す")
    parser.add_argument("--file", help="チェックする文が入ったファイル")
    parser.add_argument("--words", default=str(DEFAULT_WORDS), help="検出リスト(words.json)の場所")
    args = parser.parse_args(argv)

    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    elif args.text:
        text = " ".join(args.text)
    else:
        text = sys.stdin.read()
    text = text.strip()
    if not text:
        print("チェックする文がない。引数か標準入力で渡してほしい。", file=sys.stderr)
        return 2

    try:
        entries = load_entries(args.words)
    except (OSError, json.JSONDecodeError, KeyError) as e:
        print(f"検出リストを読めなかった: {e}", file=sys.stderr)
        return 2

    findings = check(text, entries)
    if args.json:
        print(json.dumps({"text": text, "findings": findings}, ensure_ascii=False, indent=2))
    else:
        print_human(text, findings)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
