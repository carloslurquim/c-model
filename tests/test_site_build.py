"""Markdown spider output and local link validation."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from scripts.build_site import build


def test_site_discovers_documents_and_rewrites_links(tmp_path: Path) -> None:
    (tmp_path / "docs/perf/charts").mkdir(parents=True)
    (tmp_path / "site").mkdir()
    shutil.copy2("README.md", tmp_path / "README.md")
    shutil.copy2("CHANGELOG.md", tmp_path / "CHANGELOG.md")
    shutil.copy2("site/index.html", tmp_path / "site/index.html")
    shutil.copy2("site/style.css", tmp_path / "site/style.css")
    shutil.copy2("docs/banner.png", tmp_path / "docs/banner.png")
    shutil.copy2(
        "docs/perf/charts/build-metrics.svg",
        tmp_path / "docs/perf/charts/build-metrics.svg",
    )
    (tmp_path / "docs/new.md").write_text("# New page\n\n[CLI](cli.md)\n", encoding="utf-8")
    (tmp_path / "docs/cli.md").write_text("# CLI\n", encoding="utf-8")
    for name in (
        "config",
        "language",
        "security",
        "scheduler",
        "getting-started",
        "development",
        "troubleshooting",
        "performance",
        "python-scripting",
    ):
        (tmp_path / f"docs/{name}.md").write_text(f"# {name}\n", encoding="utf-8")
    (tmp_path / "docs/perf/data.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "docs/perf/charts/build-metrics.svg").write_text("<svg/>\n", encoding="utf-8")
    (tmp_path / "LICENSE").write_text("MIT\n", encoding="utf-8")
    output = tmp_path / "site-dist"
    build(tmp_path, output)
    index = json.loads((output / "docs-index.json").read_text(encoding="utf-8"))
    assert {entry["slug"] for entry in index} >= {"readme", "docs-new", "docs-cli"}
    assert 'href="#/docs/docs-cli"' in (output / "docs/docs-new.html").read_text(encoding="utf-8")
    assert "__README__" in (tmp_path / "site/index.html").read_text(encoding="utf-8")
    assert (output / "index.html").stat().st_size > 1000
    assert (output / "docs/docs-new.html").stat().st_size < 1000
    assert 'src="assets/docs/banner.png"' in (output / "index.html").read_text(encoding="utf-8")
    assert 'href="assets/LICENSE"' in (output / "index.html").read_text(encoding="utf-8")
    assert (output / "assets/LICENSE").is_file()
    assert (output / "assets/docs/perf/data.json").is_file()
