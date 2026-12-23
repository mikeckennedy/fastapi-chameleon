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


def append_user_guide(site: Path) -> int:
    """Add the user guide, the skill and llms-full.txt to llms.txt; return the number of guide pages.

    Great Docs 0.18.0 lists only the API reference there; the release after it should list the guide too.
    The pages, their order and their titles come from the sidebar it generated. Finding none is an error:
    the sidebar's format has changed.
    """
    llms = site / 'llms.txt'
    text = llms.read_text(encoding='utf-8')
    if '### User Guide' in text:
        print('llms.txt: Great Docs lists the user guide itself now, so append_user_guide() can go')
        return 0
    config = (PKG_DIR / 'docs-source' / 'great-docs.yml').read_text(encoding='utf-8')
    site_url = re.search(r'(?m)^site_url:\s*["\']?([^"\'\s]+)', config)
    if site_url is None:
        raise SystemExit('llms.txt: great-docs.yml has no site_url, so there is no address to link the guide to')
    base = site_url[1]
    quarto = (PKG_DIR / 'docs-source' / '_quarto' / 'default' / '_quarto.yml').read_text(encoding='utf-8')
    guide = re.search(r'(?ms)^ *- id: user-guide\n(.*?)(?=^ *- id: |\Z)', quarto)

    pages = 0
    loose: list[str] = []  # pages outside any section, such as the guide's index
    sections: list[str] = []
    section_indent = None
    entry = re.compile(r'^( *)- (?:section: (.+)|text: (.+)\n +href: (user-guide/\S+)\.qmd)$', re.MULTILINE)
    for m in entry.finditer(guide.group(1) if guide else ''):
        indent = len(m[1])
        title = (m[2] or m[3]).strip('"\'')
        if m[2]:
            section_indent = indent
            sections += ['', f'#### {title}', '']
            continue
        inside = section_indent is not None and indent > section_indent
        (sections if inside else loose).append(f'- [{title}]({base}{m[4]}.html)')
        pages += 1
    if pages == 0:
        raise SystemExit('llms.txt: no user guide pages found in the generated _quarto.yml; its format has changed')

    lines = ['### User Guide', *([''] if loose else []), *loose, *sections, '', '### Agent Skill and Full Context', '']
    lines.append(f'- [Agent Skill (SKILL.md)]({base}skill.md): how to use the package, in one page for AI agents')
    lines.append(
        f'- [Full Documentation (llms-full.txt)]({base}llms-full.txt): the API reference and guide in one file'
    )
    llms.write_text(text.rstrip() + '\n\n' + '\n'.join(lines) + '\n', encoding='utf-8')
    return pages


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
    print(f'llms.txt: added {append_user_guide(SITE)} user guide pages')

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
