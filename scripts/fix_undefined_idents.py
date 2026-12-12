"""Neutralise undefined identifiers in a generated ESM plugin.js, one round at a time.

Long-form i18n bundles are machine-generated: keys whose value came from a spread of
another module end up as bare identifiers. That is valid syntax (`node --check` passes)
but throws ReferenceError at module evaluation, so the host reports
`Plugin "x" failed to load: <name> is not defined` and nothing else loads.

Each failure only surfaces the first offender, so loop: import the module in node, read
the name out of the error, neutralise every occurrence, repeat.

Usage: python fix_undefined_idents.py <plugin.js> [--tries 40]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess
import tempfile

HOST_GLOBALS = {"document", "window", "navigator", "localStorage", "fetch"}


def evaluate(path: pathlib.Path) -> str:
    with tempfile.NamedTemporaryFile("wb", suffix=".mjs", delete=False) as fh:
        shutil.copyfileobj(path.open("rb"), fh)
        tmp = pathlib.Path(fh.name)
    try:
        cmd = [
            "node", "-e",
            "import('file:///" + tmp.as_posix() + "').then(()=>console.log('OK'))"
            ".catch(e=>console.log('FAIL ' + e.message))",
        ]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=180).stdout.strip()
    finally:
        tmp.unlink(missing_ok=True)


def neutralise(text: str, name: str) -> tuple[str, int]:
    total = 0
    # key: <name>,   |   key: <name>   (end of line)
    text, n = re.subn(rf"(:|,)\s*{re.escape(name)}\s*(,|$)", r"\1 {}\2", text, flags=re.M)
    total += n
    # key: <name>[..]   (member access, e.g. X['en'])
    text, n = re.subn(rf"(:|,)\s*{re.escape(name)}\[[^\]]*\]\s*(,|$)", r"\1 {}\2", text, flags=re.M)
    total += n
    # ...<name>,
    text, n = re.subn(rf"\.\.\.\s*{re.escape(name)}\s*,", "", text)
    total += n
    return text, total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--tries", type=int, default=40)
    args = ap.parse_args()

    path = pathlib.Path(args.path)
    for round_no in range(args.tries):
        out = evaluate(path)
        if out.startswith("OK"):
            print(f"✅ 模块求值通过（第 {round_no} 轮）")
            return
        m = re.search(r"(\w+) is not defined", out)
        if not m:
            raise SystemExit(f"非 ReferenceError，人工看：{out[:300]}")
        name = m.group(1)
        if name in HOST_GLOBALS:
            raise SystemExit(f"触到宿主全局 {name}，需人工判断")
        text, n = neutralise(path.read_text(encoding="utf-8"), name)
        path.write_text(text, encoding="utf-8")
        print(f"  轮 {round_no}: {name} → 中和 {n} 处")
    raise SystemExit("轮次用尽仍未收敛")


if __name__ == "__main__":
    main()
