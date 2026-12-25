#!/usr/bin/env python3
"""未調整AIの言い回しチェッカー。

文を受け取り、AI語・ほっこり語・型（〜係、〜側、文末の〜そう、「」で括る等）を
検出して、分類と人間語への言い換え候補を出す。Python標準ライブラリのみ。

使い方:
  python3 scripts/check.py "チェックしたい文"
  echo "チェックしたい文" | python3 scripts/check.py
  python3 scripts/check.py --json "チェックしたい文"
  python3 scripts/check.py --file draft.txt
  python3 scripts/check.py --no-hokkori "チェックしたい文"  # その回だけほっこり語を検出しない

スキルフォルダの settings.json があれば読む。erase_hokkori が false なら
ほっこり語を検出しない。--hokkori / --no-hokkori があればそちらを優先する。

終了コード: 検出なし=0、検出あり=1、エラー=2
"""
import argparse
import json
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORDS = SKILL_ROOT / "data" / "words.json"
SETTINGS_FILE = SKILL_ROOT / "settings.json"


def load_settings(path=SETTINGS_FILE):
    """入れる前に選んだ設定を読む。なければ空。"""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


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
    # 同じ語で範囲が重なる検出は、長い方だけ残す
    # （置く と 置いとく のような別の語の重なりは両方残す）
    findings.sort(key=lambda f: (-(f["end"] - f["start"]), f["start"]))
    unique = []
    for f in findings:
        if any(
            f["word"] == u["word"] and f["start"] < u["end"] and u["start"] < f["end"]
            for u in unique
        ):
            continue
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
    parser.add_argument("--hokkori", dest="hokkori", action="store_true", default=None,
                        help="ほっこり語も検出する（settings.json より優先）")
    parser.add_argument("--no-hokkori", dest="hokkori", action="store_false",
                        help="ほっこり語を検出しない（settings.json より優先）")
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

    erase_hokkori = args.hokkori
    if erase_hokkori is None:
        erase_hokkori = load_settings().get("erase_hokkori", True)
    if not erase_hokkori:
        entries = [e for e in entries if e["category"] != "ほっこり語"]

    findings = check(text, entries)
    if args.json:
        print(json.dumps({"text": text, "findings": findings}, ensure_ascii=False, indent=2))
    else:
        print_human(text, findings)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
