"""Build a desktop plugin that localises the plugin-market descriptions.

Why this shape (see references/desktop-plugin-loader.md):
  * the host evaluates plugin.js from a Blob URL, so import.meta.url is blob: and a
    sibling .json can never be fetched -> the dictionary must travel inside the file
  * the host rejects a plugin.js over 512 KiB -> gzip + base64, and cap the Chinese

Usage:
  python build_plugin.py --catalog <plugin-catalog.json> --zh <name-to-zh.json> --out <plugin.js>

The key is the first 32 characters of the English description: market cards truncate,
so a whole-string match never fires.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import pathlib

HEAD = 32
LIMIT_BYTES = 512 * 1024

TEMPLATE = pathlib.Path(__file__).resolve().parent.parent / "templates" / "plugin.js"


def build(catalog_path: pathlib.Path, zh_path: pathlib.Path, max_chars: int):
    entries = json.loads(catalog_path.read_text(encoding="utf-8"))["entries"]
    zh = json.loads(zh_path.read_text(encoding="utf-8"))
    pairs = {}
    skipped = 0
    for entry in entries:
        name = (entry.get("name") or "").strip()
        desc = (entry.get("description") or "").strip()
        text = (zh.get(name) or "").strip()
        if len(desc) < HEAD or not text:
            skipped += 1
            continue
        pairs[desc[:HEAD]] = text[:max_chars]
    raw = json.dumps(pairs, ensure_ascii=False, separators=(",", ":")).encode()
    b64 = base64.b64encode(gzip.compress(raw, 9)).decode()
    return b64, len(pairs), skipped, len(raw)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--zh", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-chars", type=int, default=80,
                    help="中文简介截断长度；80 字 / 3000 条约 354 KiB base64")
    args = ap.parse_args()

    b64, pairs, skipped, raw_bytes = build(
        pathlib.Path(args.catalog), pathlib.Path(args.zh), args.max_chars
    )
    template = TEMPLATE.read_text(encoding="utf-8")
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("__B64__", b64), encoding="utf-8")

    size = out.stat().st_size
    print(f"字典 {pairs} 条（跳过 {skipped}），JSON {raw_bytes // 1024} KiB，base64 {len(b64) // 1024} KiB")
    print(f"plugin.js = {size} B ({size / 1024:.0f} KiB)")
    if size >= LIMIT_BYTES:
        raise SystemExit(
            "超过宿主 512 KiB 读取上限：调小 --max-chars，或按官方条目优先级裁剪 entries"
        )
    print("✅ 在 512 KiB 限制内")


if __name__ == "__main__":
    main()
