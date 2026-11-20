"""Render Graphviz ``.dot`` files to images, with automatic ``dot`` discovery.

Why this exists: Graphviz installs ``dot.exe`` but on Windows the installer
often leaves it off ``PATH``, so a plain ``dot ...`` fails in a fresh shell.
This tool finds the binary anyway (``--dot``, ``GRAPHVIZ_DOT``, ``PATH``, or
the usual install locations) and renders a whole directory in one command.

Usage
-----
    python tools/render_dot.py examples/tdd_figures/figures
    python tools/render_dot.py examples/tdd_figures/figures -f png,svg,pdf -d 220
    python tools/render_dot.py one.dot -o out --force
    python tools/render_dot.py --where          # 只打印找到的 dot 路径

Behaviour
---------
* inputs may be files or directories (searched recursively for ``*.dot``);
* outputs go next to the source unless ``-o/--outdir`` is given;
* up-to-date outputs are skipped unless ``--force``;
* stderr is captured through a temporary file (not a pipe), so it also works
  in confined environments where piped stdio is blocked.
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_FORMATS = ("png", "svg")
DEFAULT_DPI = 220

WINDOWS_CANDIDATES = (
    r"C:\Program Files\Graphviz\bin\dot.exe",
    r"C:\Program Files (x86)\Graphviz\bin\dot.exe",
    r"C:\ProgramData\chocolatey\bin\dot.exe",
)


def find_dot(explicit: str | None = None) -> Path | None:
    if explicit:
        path = Path(explicit)
        return path if path.exists() else None

    from_env = os.environ.get("GRAPHVIZ_DOT")
    if from_env and Path(from_env).exists():
        return Path(from_env)

    on_path = shutil.which("dot")
    if on_path:
        return Path(on_path)

    for candidate in WINDOWS_CANDIDATES:
        if Path(candidate).exists():
            return Path(candidate)

    for pattern in (
        r"C:\Program Files\Graphviz*\bin\dot.exe",
        r"C:\Program Files (x86)\Graphviz*\bin\dot.exe",
    ):
        matches = sorted(glob.glob(pattern))
        if matches:
            return Path(matches[0])
    return None


def collect(inputs: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in inputs:
        path = Path(raw)
        if path.is_dir():
            files.extend(sorted(path.rglob("*.dot")))
        elif path.is_file():
            files.append(path)
        else:
            print(f"skip (not found): {raw}", file=sys.stderr)
    return files


def render_one(dot: Path, source: Path, target: Path, dpi: int) -> str | None:
    """Render one file; return the error text, or ``None`` on success."""
    command = [str(dot), f"-T{target.suffix.lstrip('.')}", f"-Gdpi={dpi}",
               str(source), "-o", str(target)]
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as errors:
        result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=errors)
        errors.seek(0)
        message = errors.read().strip()
    if result.returncode != 0:
        return message or f"dot exited with {result.returncode}"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="*", help=".dot files or directories")
    parser.add_argument("-f", "--formats", default=",".join(DEFAULT_FORMATS),
                        help=f"comma separated formats (default: {','.join(DEFAULT_FORMATS)})")
    parser.add_argument("-d", "--dpi", type=int, default=DEFAULT_DPI, help=f"raster dpi (default: {DEFAULT_DPI})")
    parser.add_argument("-o", "--outdir", help="output directory (default: next to each .dot)")
    parser.add_argument("--dot", help="explicit path to the dot executable")
    parser.add_argument("--force", action="store_true", help="re-render even if the output is newer")
    parser.add_argument("--where", action="store_true", help="print the dot executable and exit")
    args = parser.parse_args(argv)

    dot = find_dot(args.dot)
    if dot is None:
        print("error: Graphviz 'dot' not found.\n"
              "  install it (winget install graphviz.graphviz) or pass --dot <path>.",
              file=sys.stderr)
        return 2
    if args.where:
        print(dot)
        return 0

    sources = collect(args.inputs)
    if not sources:
        print("nothing to render", file=sys.stderr)
        return 1

    formats = [item.strip().lstrip(".") for item in args.formats.split(",") if item.strip()]
    outdir = Path(args.outdir) if args.outdir else None
    if outdir:
        outdir.mkdir(parents=True, exist_ok=True)

    rendered = skipped = 0
    failures: list[tuple[Path, str]] = []
    for source in sources:
        base = outdir if outdir else source.parent
        for fmt in formats:
            target = base / f"{source.stem}.{fmt}"
            if not args.force and target.exists() and target.stat().st_mtime >= source.stat().st_mtime:
                skipped += 1
                continue
            error = render_one(dot, source, target, args.dpi)
            if error:
                failures.append((target, error))
            else:
                rendered += 1
                print(f"{target}")

    print(f"\nrendered {rendered}, skipped {skipped}, failed {len(failures)}")
    for target, error in failures:
        print(f"\nFAILED {target}:\n{error}", file=sys.stderr)
        if "syntax error" in error:
            print("hint: a UTF-8 BOM breaks Graphviz; write .dot files without one.",
                  file=sys.stderr)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
