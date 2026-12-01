#!/usr/bin/env python3
"""
Validate CRISP customizations and sync them into an Antigravity plugin bundle.

Zero third-party dependencies (Python 3 stdlib only).

Single source of truth lives in the CRISP repository:
  - plugin.json                          -> linked/copied as plugin.json
  - skills/**                            -> linked/copied as skills/
  - templates/**                         -> linked/copied as templates/
  - instructions/<name>.instructions.md  -> generated as rules/<name>.md
  - agents/<name>.agent.md               -> generated as agents/<name>.md
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

MAX_RULE_BYTES = 24_000

ALLOWED_PLUGIN_KEYS = frozenset(
    {
        'name',
        'displayName',
        'version',
        'description',
        'logo',
        'suggestedPrompts',
        'author',
        'homepage',
        'repository',
        'disabled',
    }
)

# Explicit mapping from Copilot agent tool aliases to Antigravity native tool names.
COPILOT_TO_AGY_TOOLS: dict[str, tuple[str, ...]] = {
    'read': ('read_file',),
    'edit': ('edit_file', 'write_file'),
    'execute': ('run_command', 'manage_task'),
    'web': ('search_web',),
    'agent': ('invoke_subagent', 'send_message'),
}

# Copilot-only tool aliases that have no separate Antigravity tool name.
DROPPED_COPILOT_TOOLS = frozenset({'search', 'todo', 'vscode/memory'})


class ValidationError(Exception):
    """Raised when CRISP source files violate Antigravity or plugin invariants."""


def split_frontmatter(text: str, path: Path) -> tuple[str, str]:
    """Split a Markdown file into (yaml_frontmatter, body).

    :param text: raw file contents
    :param path: file path for error reporting
    :return: tuple of frontmatter string (without delimiters) and body string
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != '---':
        raise ValidationError(f'{path}: missing opening YAML frontmatter delimiter (---)')
    for idx in range(1, len(lines)):
        if lines[idx].strip() == '---':
            fm = ''.join(lines[1:idx])
            body = ''.join(lines[idx + 1 :])
            return fm, body
    raise ValidationError(f'{path}: missing closing YAML frontmatter delimiter (---)')


def parse_top_level_yaml(frontmatter: str, path: Path) -> dict[str, str]:
    """Parse top-level scalar/flow-list keys from simple YAML frontmatter.

    Skips nested block keys (e.g. multi-line `handoffs:`) without needing PyYAML.

    :param frontmatter: raw YAML block between `---` delimiters
    :param path: file path for error reporting
    :return: mapping of top-level key to raw value string
    """
    result: dict[str, str] = {}
    lines = frontmatter.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith('#'):
            i += 1
            continue
        if line[0].isspace():
            # Nested block content belonging to a previous key (e.g. handoffs).
            i += 1
            continue
        match = re.match(r'^([A-Za-z0-9_-]+)\s*:(.*)$', line)
        if not match:
            raise ValidationError(f'{path}: could not parse frontmatter line: {line!r}')
        key, raw_val = match.group(1), match.group(2).strip()
        if raw_val in ('>', '>-', '|', '|-'):
            block_lines: list[str] = []
            i += 1
            while i < len(lines) and (not lines[i].strip() or lines[i][0].isspace()):
                if lines[i].strip():
                    block_lines.append(lines[i].strip())
                i += 1
            joiner = ' ' if raw_val.startswith('>') else '\n'
            result[key] = joiner.join(block_lines)
            continue
        result[key] = raw_val
        i += 1
    return result


def unquote(raw: str) -> str:
    """Strip matching single or double quotes from a YAML scalar string."""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        inner = s[1:-1]
        if s[0] == '"':
            inner = inner.replace('\\"', '"').replace('\\\\', '\\')
        else:
            inner = inner.replace("''", "'")
        return inner
    return s


def parse_flow_list(raw: str, path: Path, field: str) -> list[str]:
    """Parse a YAML flow list like `[read, search, 'vscode/memory']`."""
    s = raw.strip()
    if not (s.startswith('[') and s.endswith(']')):
        raise ValidationError(f'{path}: expected YAML flow list for `{field}`, got {raw!r}')
    inner = s[1:-1].strip()
    if not inner:
        return []
    return [unquote(item) for item in inner.split(',') if item.strip()]


def yaml_double_quote(value: str) -> str:
    """Format a string safely as a double-quoted YAML scalar."""
    escaped = value.replace('\\', '\\\\').replace('"', '\\"')
    return f'"{escaped}"'


def render_agy_rule(source_path: Path) -> tuple[str, str]:
    """Convert a Copilot `*.instructions.md` file into Antigravity `rules/<stem>.md`.

    :param source_path: path to `instructions/<stem>.instructions.md`
    :return: tuple of (target_filename, rendered_markdown)
    """
    text = source_path.read_text(encoding='utf-8')
    fm_raw, body = split_frontmatter(text, source_path)
    fm = parse_top_level_yaml(fm_raw, source_path)
    if 'applyTo' not in fm:
        raise ValidationError(f'{source_path}: missing required `applyTo` frontmatter field')

    apply_to = unquote(fm['applyTo'])
    if apply_to == '**':
        header = '---\ntrigger: always_on\n---\n'
    else:
        globs = ', '.join(part.strip() for part in apply_to.split(',') if part.strip())
        if not globs:
            raise ValidationError(f'{source_path}: empty `applyTo` glob')
        header = f'---\ntrigger: glob\nglobs: {yaml_double_quote(globs)}\n---\n'

    rendered = header + body
    byte_len = len(rendered.encode('utf-8'))
    if byte_len > MAX_RULE_BYTES:
        raise ValidationError(
            f'{source_path}: rendered rule is {byte_len} bytes, exceeding '
            f'Antigravity cap of {MAX_RULE_BYTES} bytes'
        )

    stem = source_path.name.removesuffix('.instructions.md')
    return f'{stem}.md', rendered


def render_agy_agent(source_path: Path) -> tuple[str, str]:
    """Convert a Copilot `*.agent.md` file into Antigravity `agents/<stem>.md`.

    :param source_path: path to `agents/<stem>.agent.md`
    :return: tuple of (target_filename, rendered_markdown)
    """
    text = source_path.read_text(encoding='utf-8')
    fm_raw, body = split_frontmatter(text, source_path)
    fm = parse_top_level_yaml(fm_raw, source_path)

    for required in ('name', 'description', 'tools'):
        if required not in fm or not unquote(fm[required]):
            raise ValidationError(f'{source_path}: missing required `{required}` frontmatter field')

    copilot_tools = parse_flow_list(fm['tools'], source_path, 'tools')
    agy_tools: list[str] = []
    seen: set[str] = set()
    for tool in copilot_tools:
        if tool in DROPPED_COPILOT_TOOLS:
            continue
        if tool not in COPILOT_TO_AGY_TOOLS:
            raise ValidationError(
                f'{source_path}: unmapped Copilot tool {tool!r}; '
                f'add it to COPILOT_TO_AGY_TOOLS or DROPPED_COPILOT_TOOLS in scripts/sync_agy.py'
            )
        for mapped in COPILOT_TO_AGY_TOOLS[tool]:
            if mapped not in seen:
                agy_tools.append(mapped)
                seen.add(mapped)

    stem = source_path.name.removesuffix('.agent.md')
    description = unquote(fm['description'])
    header = (
        '---\n'
        f'name: {stem}\n'
        f'description: {yaml_double_quote(description)}\n'
        'subagent: true\n'
        'mainAgent: true\n'
        f'tools: [{", ".join(agy_tools)}]\n'
        '---\n\n'
    )
    rendered = header + body.lstrip('\n')
    return f'{stem}.md', rendered


def validate_plugin_json(source_dir: Path) -> dict[str, object]:
    """Validate root `plugin.json` against Antigravity manifest requirements."""
    manifest_path = source_dir / 'plugin.json'
    if not manifest_path.is_file():
        raise ValidationError(f'{manifest_path}: missing plugin.json')
    try:
        data = json.loads(manifest_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise ValidationError(f'{manifest_path}: invalid JSON: {exc}') from exc

    if not isinstance(data, dict):
        raise ValidationError(f'{manifest_path}: root must be a JSON object')

    unknown = sorted(set(data.keys()) - ALLOWED_PLUGIN_KEYS)
    if unknown:
        raise ValidationError(
            f'{manifest_path}: unknown top-level fields (dropped by Antigravity): {unknown}'
        )
    for required in ('name', 'description'):
        val = data.get(required)
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(f'{manifest_path}: missing or empty `{required}` field')
    return data


def validate_skills(source_dir: Path) -> list[Path]:
    """Validate every skill folder under `skills/` has matching `SKILL.md` frontmatter."""
    skills_dir = source_dir / 'skills'
    if not skills_dir.is_dir():
        raise ValidationError(f'{skills_dir}: missing skills directory')
    skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
    if not skill_dirs:
        raise ValidationError(f'{skills_dir}: no skill directories found')

    for skill_dir in skill_dirs:
        skill_md = skill_dir / 'SKILL.md'
        if not skill_md.is_file():
            raise ValidationError(f'{skill_dir}: missing SKILL.md')
        fm_raw, _ = split_frontmatter(skill_md.read_text(encoding='utf-8'), skill_md)
        fm = parse_top_level_yaml(fm_raw, skill_md)
        name = unquote(fm.get('name', ''))
        desc = unquote(fm.get('description', ''))
        if name != skill_dir.name:
            raise ValidationError(
                f'{skill_md}: frontmatter name {name!r} does not match folder name {skill_dir.name!r}'
            )
        if not desc:
            raise ValidationError(f'{skill_md}: missing or empty `description`')
    return skill_dirs


def validate_and_render(source_dir: Path) -> tuple[dict[str, str], dict[str, str], list[Path]]:
    """Validate all CRISP components and render Antigravity rules and agents."""
    validate_plugin_json(source_dir)
    skill_dirs = validate_skills(source_dir)

    instructions_dir = source_dir / 'instructions'
    instruction_files = sorted(instructions_dir.glob('*.instructions.md'))
    if not instruction_files:
        raise ValidationError(f'{instructions_dir}: no *.instructions.md files found')
    rules: dict[str, str] = {}
    for path in instruction_files:
        filename, content = render_agy_rule(path)
        rules[filename] = content

    agents_dir = source_dir / 'agents'
    agent_files = sorted(agents_dir.glob('*.agent.md'))
    if not agent_files:
        raise ValidationError(f'{agents_dir}: no *.agent.md files found')
    agents: dict[str, str] = {}
    for path in agent_files:
        filename, content = render_agy_agent(path)
        agents[filename] = content

    return rules, agents, skill_dirs


def _remove_path(path: Path) -> None:
    """Remove a file, symlink, or directory tree safely."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def sync_portable_entry(source: Path, target: Path, *, link: bool, dry_run: bool) -> None:
    """Link or copy a portable file or directory (plugin.json, skills/, templates/)."""
    if link:
        if dry_run:
            print(f'  [dry-run] ln -s {source} -> {target}')
            return
        if target.is_symlink() and os.readlink(target) == str(source):
            return
        _remove_path(target)
        target.symlink_to(source)
        return

    if dry_run:
        print(f'  [dry-run] copy {source} -> {target}')
        return
    _remove_path(target)
    if source.is_dir():
        shutil.copytree(source, target)
    else:
        shutil.copy2(source, target)


def sync_generated_dir(
    target_subdir: Path,
    rendered_files: dict[str, str],
    *,
    dry_run: bool,
) -> tuple[int, int]:
    """Write generated markdown files and prune stale ones from `target_subdir`."""
    written = 0
    removed = 0

    if target_subdir.is_symlink():
        if dry_run:
            print(f'  [dry-run] replace symlink {target_subdir} with directory')
        else:
            target_subdir.unlink()

    if not dry_run:
        target_subdir.mkdir(parents=True, exist_ok=True)

    for filename, content in sorted(rendered_files.items()):
        dest = target_subdir / filename
        if dry_run:
            print(f'  [dry-run] generate {dest}')
        else:
            if dest.is_symlink():
                dest.unlink()
            if not dest.exists() or dest.read_text(encoding='utf-8') != content:
                dest.write_text(content, encoding='utf-8')
        written += 1

    if target_subdir.is_dir() and not target_subdir.is_symlink():
        for existing in sorted(target_subdir.iterdir()):
            if existing.name not in rendered_files:
                if dry_run:
                    print(f'  [dry-run] remove stale {existing}')
                else:
                    _remove_path(existing)
                removed += 1

    return written, removed


def uninstall_agy(target_dir: Path, *, dry_run: bool) -> None:
    """Remove the synced Antigravity plugin directory cleanly."""
    if not target_dir.exists() and not target_dir.is_symlink():
        print(f'Antigravity plugin not present at {target_dir}; nothing to uninstall.')
        return
    if not target_dir.is_symlink() and not (target_dir / 'plugin.json').exists():
        raise ValidationError(
            f'Refusing to remove {target_dir}: missing plugin.json (not a CRISP plugin directory)'
        )
    if dry_run:
        print(f'  [dry-run] rm -rf {target_dir}')
        return
    _remove_path(target_dir)
    print(f'Removed Antigravity plugin at {target_dir}.')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Validate CRISP and sync it into an Antigravity plugin directory.'
    )
    parser.add_argument(
        '--source-dir',
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help='CRISP repository root (default: parent of scripts/).',
    )
    parser.add_argument(
        '--target-dir',
        type=Path,
        default=Path.home() / '.gemini' / 'config' / 'plugins' / 'crisp',
        help='Target Antigravity plugin directory.',
    )
    parser.add_argument(
        '--link',
        action='store_true',
        help='Symlink portable assets (plugin.json, skills/, templates/) instead of copying.',
    )
    parser.add_argument(
        '--check',
        action='store_true',
        help='Validate source files and frontmatter mappings without writing anything.',
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Preview sync actions without modifying the target directory.',
    )
    parser.add_argument(
        '--uninstall',
        action='store_true',
        help='Remove the Antigravity plugin directory.',
    )
    args = parser.parse_args(argv)

    source_dir = args.source_dir.resolve()
    target_dir = args.target_dir.expanduser()

    try:
        if args.uninstall:
            uninstall_agy(target_dir, dry_run=args.dry_run)
            return 0

        rules, agents, skill_dirs = validate_and_render(source_dir)
        if args.check:
            print(
                f'CRISP check OK: {len(rules)} rules, {len(agents)} agents, '
                f'{len(skill_dirs)} skills, plugin.json valid.'
            )
            return 0

        if not args.dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)

        print(
            f'Syncing CRISP Antigravity plugin -> {target_dir} '
            f'({"symlink" if args.link else "copy"} portable assets)...'
        )
        for name in ('plugin.json', 'skills', 'templates'):
            src = source_dir / name
            if src.exists():
                sync_portable_entry(src, target_dir / name, link=args.link, dry_run=args.dry_run)

        n_rules, stale_rules = sync_generated_dir(
            target_dir / 'rules', rules, dry_run=args.dry_run
        )
        n_agents, stale_agents = sync_generated_dir(
            target_dir / 'agents', agents, dry_run=args.dry_run
        )
        stale_note = (
            f', {stale_rules + stale_agents} stale removed'
            if (stale_rules + stale_agents)
            else ''
        )
        print(
            f'Done (agy): {n_rules} rules, {n_agents} agents generated; '
            f'{len(skill_dirs)} skills + templates synced{stale_note}.'
        )
        return 0
    except ValidationError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
