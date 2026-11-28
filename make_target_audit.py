"""Static checker for a restricted literal subset of Makefile rules."""
from __future__ import annotations
import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SKIP_DIRS = {'.git', '__pycache__', '.venv'}

@dataclass
class Issue:
    file: str
    line: int
    code: str

@dataclass
class Report:
    rules: int
    targets: int
    cycles: list[list[str]]
    issues: list[Issue]

def _strip_comment(line: str) -> str:
    for index, char in enumerate(line):
        if char == '#':
            backslashes = 0
            cursor = index - 1
            while cursor >= 0 and line[cursor] == '\\':
                backslashes += 1; cursor -= 1
            if backslashes % 2 == 0:
                return line[:index]
    return line

def _logical_lines(text: str):
    pending = ''
    start = 0
    for number, physical in enumerate(text.splitlines(), 1):
        if not pending and physical.startswith('\t'):
            continue  # Recipe lines are intentionally never interpreted or executed.
        line = physical.rstrip()
        if not pending:
            start = number
        if line.endswith('\\'):
            pending += line[:-1] + ' '
        else:
            yield start, pending + line
            pending = ''
    if pending:
        yield start, pending

def _separator(line: str):
    escaped = False
    for i, char in enumerate(line):
        if escaped:
            escaped = False; continue
        if char == '\\':
            escaped = True; continue
        if char == ':' and i + 1 < len(line) and line[i + 1] == '=':
            return None
        if char == ':':
            if i + 1 < len(line) and line[i + 1] == ':':
                return i, '::'
            return i, ':'
    return None

def _strong_components(graph):
    index = 0; stack = []; on_stack = set(); indices = {}; low = {}; result = []
    def visit(node):
        nonlocal index
        indices[node] = low[node] = index; index += 1
        stack.append(node); on_stack.add(node)
        for neighbor in graph[node]:
            if neighbor not in indices:
                visit(neighbor); low[node] = min(low[node], low[neighbor])
            elif neighbor in on_stack:
                low[node] = min(low[node], indices[neighbor])
        if low[node] == indices[node]:
            component = []
            while True:
                item = stack.pop(); on_stack.remove(item); component.append(item)
                if item == node: break
            if len(component) > 1 or node in graph[node]: result.append(sorted(component))
    for node in sorted(graph):
        if node not in indices: visit(node)
    return sorted(result)

def audit_text(text: str, path: str = '<input>') -> Report:
    definitions: dict[str, tuple[str, int]] = {}
    dependencies: dict[str, set[str]] = {}
    phony: set[str] = set()
    issues: list[Issue] = []
    rule_count = 0
    for line_number, raw in _logical_lines(text):
        line = _strip_comment(raw).strip()
        if not line or line.startswith('include ') or line.startswith('-include '):
            continue
        if re.match(r'^[A-Za-z_][A-Za-z0-9_]*\s*(?::=|\?=|\+=|!=|=)', line):
            continue
        separator = _separator(line)
        if separator is None:
            continue
        position, kind = separator
        left = line[:position].strip()
        right = line[position + len(kind):].split(';', 1)[0].strip()
        targets = left.split()
        prereqs = right.split()
        if targets == ['.PHONY']:
            phony.update(token for token in prereqs if '$' not in token and '%' not in token)
            continue
        if not targets or any('$' in token or '%' in token for token in targets):
            continue  # Runtime-expanded and pattern rules are outside this literal analysis.
        rule_count += 1
        literal_prereqs = [token for token in prereqs if '$' not in token and '%' not in token]
        for target in targets:
            old = definitions.get(target)
            if old is not None:
                old_kind, _old_line = old
                if old_kind != kind:
                    issues.append(Issue(path, line_number, 'mixed_rule_separator'))
                elif kind == ':':
                    issues.append(Issue(path, line_number, 'duplicate_target_rule'))
            else:
                definitions[target] = (kind, line_number)
                dependencies[target] = set()
            dependencies.setdefault(target, set()).update(literal_prereqs)
    for target in sorted(phony):
        if target not in definitions:
            issues.append(Issue(path, 0, 'phony_without_rule'))
    graph = {target: {dep for dep in deps if dep in definitions} for target, deps in dependencies.items()}
    cycles = _strong_components(graph)
    for component in cycles:
        issues.append(Issue(path, 0, 'dependency_cycle'))
    issues.sort(key=lambda item: (item.line, item.code))
    return Report(rule_count, len(definitions), cycles, issues)

def audit_file(path: Path) -> Report:
    return audit_text(path.read_text(encoding='utf-8-sig', errors='strict'), path.name)

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Statically audit literal Makefile targets; recipes are never executed.')
    parser.add_argument('file', type=Path)
    args = parser.parse_args(argv)
    try:
        report = audit_file(args.file)
    except UnicodeError:
        print(json.dumps(asdict(Report(0, 0, [], [Issue(args.file.name, 0, 'invalid_utf8')]))))
        return 2
    except OSError as exc:
        print(f'error: cannot read Makefile ({exc.__class__.__name__})', file=sys.stderr)
        return 2
    print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    return 1 if report.issues else 0

if __name__ == '__main__':
    raise SystemExit(main())
