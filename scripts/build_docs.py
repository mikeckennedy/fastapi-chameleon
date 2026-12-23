#!/usr/bin/env python3
"""Build the docs and mirror the static site into the committed repo-root docs/ folder.

The docs sources (great-docs.yml, user_guide/, skills/) live in ``docs-source/``. Great Docs
writes its site into an ephemeral ``docs-source/_site/`` directory (gitignored and regenerated
each build). This script runs the build, then mirrors that output into the repo-root ``docs/``
folder that is committed and served by nginx. For this project the package lives at the git
root, so PKG_DIR == REPO_ROOT.

Run it with a GitHub token. Without one the anonymous API rate limit can silently cost the site
its changelog page or version badge::

    GH_TOKEN=$(gh auth token) python3 scripts/build_docs.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
PKG_DIR = _SCRIPTS.parent  # dir with pyproject.toml (also the git root here)
REPO_ROOT = PKG_DIR  # package is at the git root -> docs/ is committed beside pyproject.toml
SITE = PKG_DIR / 'docs-source' / '_site'
DEST = REPO_ROOT / 'docs'

# Files Great Docs only writes when the package imported cleanly in its build environment (llms-full.txt)
# or when the hand-written skill was found (skill.md and its .well-known copies). Great Docs prints a
# warning and still reports success when they are skipped, so check the output instead of the log.
REQUIRED = (
    'llms.txt',
    'llms-full.txt',
    'skill.md',
    '.well-known/agent-skills/index.json',
    '.well-known/agent-skills/fastapi-chameleon/SKILL.md',
    'changelog.html',  # missing when the GitHub API rate limit is hit; see the docstring
)

# Code on a reference page, in the HTML and in its Markdown copy.
HTML_CODE = re.compile(r'<code[^>]*>.*?</code>', re.DOTALL)
MD_CODE = re.compile(r'`[^`\n]+`')


def restore_ellipses(site: Path) -> int:
    """Put `...` back in the reference's code spans; return the number of spans fixed."""
    fixed = 0
    for page in sorted((site / 'reference').glob('*')):
        if page.suffix not in ('.html', '.md'):
            continue
        text = page.read_text(encoding='utf-8')
        pattern = HTML_CODE if page.suffix == '.html' else MD_CODE
        new_text = pattern.sub(lambda m: m.group(0).replace('…', '...'), text)
        if new_text != text:
            fixed += sum('…' in span for span in pattern.findall(text))
            page.write_text(new_text, encoding='utf-8')
    return fixed


def main() -> int:
    # Always the latest Great Docs, never a copy from the project venv. --with-editable installs the
    # package beside it so it can be imported; without that llms-full.txt is silently skipped.
    cmd = [
        'uvx',
        '--python',
        '3.14',
        '--from',
        'great-docs@latest',
        '--with-editable',
        str(PKG_DIR),
        'great-docs',
        'build',
        '--config',
        'docs-source/great-docs.yml',
    ]
    if subprocess.run(cmd, cwd=PKG_DIR).returncode != 0:
        return 1
    if not SITE.is_dir():
        print(f'build output missing: {SITE}', file=sys.stderr)
        return 1
    missing = [name for name in REQUIRED if not (SITE / name).is_file()]
    if missing:
        print(f'build output incomplete, missing: {", ".join(missing)}', file=sys.stderr)
        return 1
    if DEST.exists():
        shutil.rmtree(DEST)
    shutil.copytree(SITE, DEST)

    # In a parameter's type, Pandoc turns `Callable[..., R]` into `Callable[…, R]`, with one ellipsis
    # character, which isn't valid Python once copied (Great Docs 0.18.0).
    spans = restore_ellipses(DEST)
    print(f'Code spans with "..." restored: {spans}')
    if spans == 0:
        print('WARNING: none restored; if reference/template.html is right without it, this can go', file=sys.stderr)
    print(f'Mirrored -> {DEST} ({sum(1 for p in DEST.rglob("*") if p.is_file())} files)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
