#!/usr/bin/env python3
"""Check repo skills against the Agent Skills format (https://agentskills.io/specification).

Canonical skills: .agents/skills/<name>/SKILL.md. Claude Code discovery: .claude/skills/<name> must be a
relative symlink to ../../.agents/skills/<name>. Rows OK|FAIL; last line skills_check: OK|FAILED.
"""
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CANON = ROOT / '.agents' / 'skills'
CLAUDE = ROOT / '.claude' / 'skills'
NAME = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
LINK = re.compile(r'\]\(([^)#\s]+)\)')


def frontmatter(text):
    if not text.startswith('---\n'):
        return None
    end = text.find('\n---\n', 4)
    if end < 0:
        return None
    fields = {}
    for line in text[4:end].splitlines():
        m = re.match(r'^([a-z_-]+):\s*(.*)$', line)
        if m:
            fields[m.group(1)] = m.group(2).strip()
    return fields


def check_skill(d):
    errors = []
    f = d / 'SKILL.md'
    if not f.is_file():
        return ['SKILL.md missing']
    text = f.read_text(encoding='utf-8')
    fm = frontmatter(text)
    if fm is None:
        return ['no YAML frontmatter']
    name, desc = fm.get('name', ''), fm.get('description', '')
    if not (NAME.match(name) and len(name) <= 64):
        errors.append('name %r not lowercase-hyphen <= 64' % name)
    if name != d.name:
        errors.append('name %r != directory %r' % (name, d.name))
    if not 1 <= len(desc) <= 1024:
        errors.append('description length %d not 1..1024' % len(desc))
    if 'claude' in name or 'anthropic' in name:
        errors.append('reserved word in name')
    lines = text.count('\n')
    if lines > 500:
        errors.append('SKILL.md %d lines > 500' % lines)
    for target in LINK.findall(text):
        if '://' not in target and not (d / target).exists():
            errors.append('broken link ' + target)
    return errors


def check_link(name):
    link = CLAUDE / name
    want = os.path.join('..', '..', '.agents', 'skills', name)
    if not link.is_symlink():
        return ['.claude/skills/%s is not a symlink' % name]
    if os.readlink(link) != want:
        return ['.claude/skills/%s -> %s, want %s' % (name, os.readlink(link), want)]
    if not (link / 'SKILL.md').is_file():
        return ['.claude/skills/%s does not resolve' % name]
    return []


def main():
    failed = False
    skills = sorted(p for p in CANON.iterdir() if p.is_dir())
    for d in skills:
        errors = check_skill(d) + check_link(d.name)
        failed |= bool(errors)
        print('%-4s %s %s' % ('FAIL' if errors else 'OK', d.name, '; '.join(errors)))
    extra = sorted(p.name for p in CLAUDE.iterdir() if p.name not in {d.name for d in skills}) if CLAUDE.is_dir() else []
    for name in extra:
        failed = True
        print('FAIL .claude/skills/%s has no canonical skill' % name)
    print('skills_check: ' + ('FAILED' if failed else 'OK'))
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
