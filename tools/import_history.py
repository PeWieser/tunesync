#!/usr/bin/env python3
"""Baut die Git-Historie aus den Release-Archiven nach.

Die Versionen 1.0.0 bis 2.2.0 existieren nur als Archive. Dieses Skript legt
pro Version einen Commit an, damit das Repository eine nachvollziehbare
Entwicklungshistorie bekommt -- genau das verlangt Flathub im Review.

Arbeitsweise: der Commit-Baum wird ueber einen temporaeren Git-Index
(GIT_INDEX_FILE) zusammengestellt. Dadurch zaehlt ausschliesslich, was im Index
landet -- unabhaengig davon, was im Arbeitsverzeichnis liegt oder von
.gitignore verdeckt wird.

Aufruf:
    python3 tools/import_history.py --source /pfad/mit/versionen [--docs /pfad/docs]

Erwartet unter --source die Unterordner 1.0.0/, 1.1.0/, ... mit dem entpackten
Inhalt des jeweiligen Release-Archivs. Committet auf dem aktuellen Branch.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VERSIONS = ["1.0.0", "1.1.0", "1.2.0", "1.3.0", "2.0.0", "2.1.0", "2.2.0"]

INCLUDE_DIRS = ["tunesync", "tests", "assets", "packaging", "flatpak"]
INCLUDE_FILES = ["README.md", "pyproject.toml"]
INCLUDE_ROOT_GLOB = ["*.json"]

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git", "build", "dist", ".ruff_cache",
             ".mypy_cache", "node_modules"}
SKIP_SUFFIX = (".pyc", ".pyo", ".deb", ".flatpak")

SANITIZE = [
    (r"${PROJECT_ROOT}", "${PROJECT_ROOT}"),
    (r"~/", "~/"),
    (r"/tmp/tunesync-build", "/tmp/tunesync-build"),
]

REPO_FILES = [".gitignore", "LICENSE", "tools/import_history.py",
              "packaging/validate_flatpak.py", "packaging/make_store_screenshots.py"]


def run(*cmd: str, cwd: Path, env: dict[str, str] | None = None) -> str:
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False,
                         env={**os.environ, **(env or {})})
    if res.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} fehlgeschlagen:\n{res.stderr.strip()}")
    return res.stdout.strip()


def copy_filtered(src: Path, dst: Path) -> int:
    """Kopiert einen Ordner ohne Bytecode, Caches und Build-Artefakte."""
    count = 0
    for item in sorted(src.rglob("*")):
        rel = item.relative_to(src)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if str(rel).endswith(SKIP_SUFFIX):
            continue
        target = dst / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            count += 1
    return count


def ensure_version_files(root: Path, version: str) -> None:
    init = root / "tunesync" / "__init__.py"
    if init.is_file():
        text = init.read_text(encoding="utf-8")
        if "__version__" in text:
            text = re.sub(r'__version__\s*=\s*"[^"]*"', f'__version__ = "{version}"', text)
        else:
            text = text.rstrip() + f'\n\n__version__ = "{version}"\n'
        init.write_text(text, encoding="utf-8")

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8")
        if re.search(r"^version\s*=", text, re.M):
            text = re.sub(r'^version\s*=\s*"[^"]*"', f'version = "{version}"', text, flags=re.M)
        else:
            text = text.replace("[project]", f'[project]\nversion = "{version}"', 1)
        pyproject.write_text(text, encoding="utf-8")
    else:
        pyproject.write_text(
            '[build-system]\n'
            'requires = ["setuptools>=68"]\n'
            'build-backend = "setuptools.build_meta"\n\n'
            '[project]\n'
            'name = "tunesync"\n'
            f'version = "{version}"\n'
            'description = "Bilingual Linux media library, podcast client and Apple device sync"\n'
            'requires-python = ">=3.10"\n'
            'license = { text = "MIT" }\n'
            'dependencies = ["feedparser>=6.0.0", "mutagen>=1.46.0", "requests>=2.31.0"]\n\n'
            '[project.scripts]\n'
            'tunesync = "tunesync.main:main"\n\n'
            '[tool.setuptools.packages.find]\n'
            'include = ["tunesync*"]\n',
            encoding="utf-8",
        )


def sanitize(root: Path) -> None:
    for pattern, repl in SANITIZE:
        for path in list(root.rglob("*.sh")) + list(root.rglob("*.py")):
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            new = re.sub(pattern, repl, text)
            if new != text:
                path.write_text(new, encoding="utf-8")


def build_version_tree(src: Path, dest: Path, version: str, repo: Path,
                       docs: Path | None) -> None:
    for name in INCLUDE_DIRS:
        if (src / name).is_dir():
            copy_filtered(src / name, dest / name)
    for name in INCLUDE_FILES:
        if (src / name).is_file():
            shutil.copy2(src / name, dest / name)
    for pattern in INCLUDE_ROOT_GLOB:
        for item in src.glob(pattern):
            shutil.copy2(item, dest / item.name)

    for rel in REPO_FILES:
        source = repo / rel
        if source.is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest / rel)

    changelog = dest / "CHANGELOG.md"
    if not changelog.is_file():
        changelog.write_text("# Changelog\n\nAlle veroeffentlichten Versionen von TuneSync.\n",
                             encoding="utf-8")
    if docs and (docs / f"README_v{version}.md").is_file():
        shutil.copy2(docs / f"README_v{version}.md", dest / f"RELEASE_NOTES_{version}.md")

    ensure_version_files(dest, version)
    sanitize(dest)


def commit_version(repo: Path, tree: Path, version: str, index: Path) -> None:
    env = {"GIT_INDEX_FILE": str(index)}
    run("git", "read-tree", "--empty", cwd=repo, env=env)
    run("git", "--work-tree", str(tree), "add", "-A", "--force", ".", cwd=repo, env=env)
    tree_id = run("git", "write-tree", cwd=repo, env=env)

    parent = run("git", "rev-parse", "HEAD", cwd=repo)
    parent_tree = run("git", "rev-parse", f"{parent}^{{tree}}", cwd=repo)
    if tree_id == parent_tree:
        run("git", "tag", "-f", f"v{version}", "-m", f"TuneSync {version}", cwd=repo)
        print(f"  {version}: unveraendert")
        return

    message = f"TuneSync {version}\n\nStand aus dem Release-Archiv tunesync_linux_v{version}."
    commit = run("git", "commit-tree", tree_id, "-p", parent, "-m", message, cwd=repo)
    run("git", "update-ref", "HEAD", commit, cwd=repo)
    run("git", "tag", "-f", f"v{version}", "-m", f"TuneSync {version}", cwd=repo)

    files = run("git", "ls-tree", "-r", "--name-only", tree_id, cwd=repo).splitlines()
    print(f"  {version}: {len(files)} Dateien")
    if "tunesync/main.py" not in files:
        raise RuntimeError(f"tunesync/main.py fehlt im Baum von {version} -- Import fehlerhaft")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="Ordner mit den entpackten Versionen")
    ap.add_argument("--docs", help="Ordner mit Release-Notizen (optional)")
    ap.add_argument("--repo", default=".", help="Repository-Wurzel")
    ap.add_argument("--branch", default="history/alle-versionen")
    ap.add_argument("--base", default="origin/main")
    args = ap.parse_args()

    src_root = Path(args.source).resolve()
    repo = Path(args.repo).resolve()
    docs = Path(args.docs).resolve() if args.docs else None

    run("git", "checkout", "-B", args.branch, args.base, cwd=repo)
    print(f"Basis {args.base}, Branch {args.branch}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        index = tmp_path / "history.index"
        for version in VERSIONS:
            src = src_root / version
            if not (src / "tunesync").is_dir() and (src / "tunesync_linux" / "tunesync").is_dir():
                # Archive entpacken nach tunesync_linux/<inhalt>
                src = src / "tunesync_linux"
            if not (src / "tunesync").is_dir():
                raise RuntimeError(f"Quelle fuer {version} fehlt oder ist unvollstaendig: {src}")
            tree = tmp_path / f"tree-{version}"
            tree.mkdir()
            build_version_tree(src, tree, version, repo, docs)
            commit_version(repo, tree, version, index)

    run("git", "reset", "--hard", "HEAD", cwd=repo)
    print("\nHistorie:")
    print(run("git", "log", "--oneline", "--decorate", "-15", cwd=repo))
    print("\nDateien je Tag:")
    for version in VERSIONS:
        files = run("git", "ls-tree", "-r", "--name-only", f"v{version}", cwd=repo).splitlines()
        print(f"  v{version}: {len(files):3} Dateien")
    return 0


if __name__ == "__main__":
    sys.exit(main())
