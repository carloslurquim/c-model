#!/usr/bin/env python3
"""Build the static documentation spider and hash-routed site."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

try:
    from markdown_it import MarkdownIt
except ImportError as exc:
    raise SystemExit("build_site.py requires markdown-it-py; run uv sync") from exc

ROOT = Path(__file__).resolve().parent.parent
MARKDOWN = MarkdownIt("commonmark", {"html": True})


def slug_for(path: Path, root: Path) -> str:
    relative = path.relative_to(root)
    if relative == Path("README.md"):
        return "readme"
    if relative == Path("CHANGELOG.md"):
        return "changelog"
    return "-".join(relative.with_suffix("").parts).lower()


def rewrite_links(rendered: str, source: Path, root: Path) -> str:
    def replace(match: re.Match[str]) -> str:
        prefix, target = match.groups()
        parsed = urlparse(target)
        if parsed.scheme or target.startswith(("#", "//")):
            external = (
                ' target="_blank" rel="noopener"' if parsed.scheme in {"http", "https"} else ""
            )
            return f'{prefix}{target}"{external}'
        path, suffix = target.split("#", 1) if "#" in target else (target, "")
        if path.endswith(".md"):
            resolved = (source.parent / path).resolve().relative_to(root)
            route = "#/docs/" + slug_for(root / resolved, root)
            target = route + ("#" + suffix if suffix else "")
        elif path and not path.startswith("data:"):
            resolved = (source.parent / path).resolve().relative_to(root)
            target = "assets/" + resolved.as_posix()
        return f'{prefix}{target}"'

    return re.sub(r'((?:href|src)=")([^"]+)"', replace, rendered)


def check_links(paths: list[Path], root: Path) -> None:
    missing: list[str] = []
    for source in paths:
        text = source.read_text(encoding="utf-8")
        targets = re.findall(r"\[[^]]*\]\(([^) ]+)", text)
        targets.extend(re.findall(r'<img[^>]+src="([^"]+)"', text))
        for target in targets:
            if urlparse(target).scheme or target.startswith(("#", "//")):
                continue
            path = target.split("#", 1)[0]
            if path and not (source.parent / path).resolve().exists():
                missing.append(f"{source.relative_to(root)}: {target}")
    if missing:
        raise SystemExit("broken local links:\n" + "\n".join(missing))


def build(root: Path, output: Path) -> None:
    documents = [root / "README.md", root / "CHANGELOG.md"]
    documents.extend(sorted((root / "docs").rglob("*.md")))
    documents = [path for path in documents if path.name != "RELEASE_CHECKLIST.md"]
    check_links(documents, root)
    if output.exists():
        shutil.rmtree(output)
    (output / "docs").mkdir(parents=True)
    (output / "assets").mkdir()
    index = []
    fragments: dict[str, str] = {}
    assets: set[Path] = set()
    for path in documents:
        slug = slug_for(path, root)
        title = next(
            (
                line.lstrip("# ")
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.startswith("#")
            ),
            slug,
        )
        fragment = rewrite_links(MARKDOWN.render(path.read_text(encoding="utf-8")), path, root)
        for target in re.findall(r'(?:href|src)="(assets/[^"]+)"', fragment):
            assets.add(root / target.removeprefix("assets/"))
        (output / "docs" / f"{slug}.html").write_text(fragment, encoding="utf-8")
        fragments[slug] = fragment
        index.append({"slug": slug, "title": title})
    (output / "docs-index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    template = (root / "site/index.html").read_text(encoding="utf-8")
    (output / "index.html").write_text(
        template.replace("__README__", fragments["readme"]), encoding="utf-8"
    )
    shutil.copy2(root / "site/style.css", output / "style.css")
    for source in sorted(assets):
        target = output / "assets" / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    check_output(output)
    print(f"site built: {len(documents)} documents, {output}")


def check_output(output: Path) -> None:
    """Fail when a generated local link or asset is absent from the site."""
    missing: list[str] = []
    for page in output.rglob("*.html"):
        for target in re.findall(r'(?:href|src)="([^"]+)"', page.read_text(encoding="utf-8")):
            if target.startswith(("http:", "https:", "#", "data:")):
                continue
            path = target.split("#", 1)[0]
            if path and not (output / path).is_file():
                missing.append(f"{page.relative_to(output)}: {target}")
    if missing:
        raise SystemExit("broken generated assets:\n" + "\n".join(missing))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    build(args.root.resolve(), args.output or args.root / "site-dist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
