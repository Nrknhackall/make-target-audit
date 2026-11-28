import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from make_target_audit import audit_text, audit_file

ROOT = Path(__file__).resolve().parents[1]

class MakeAuditTests(unittest.TestCase):
    def test_acyclic_target_graph_and_phony(self):
        r = audit_text('.PHONY: all test\nall: build\ntest: build\nbuild: compile\ncompile:\n')
        self.assertEqual((r.rules, r.cycles, r.issues), (4, [], []))

    def test_dependency_cycle(self):
        r = audit_text('a: b\nb: c\nc: a\n')
        self.assertEqual(r.cycles, [['a', 'b', 'c']])
        self.assertIn('dependency_cycle', [i.code for i in r.issues])

    def test_self_cycle(self):
        self.assertEqual(audit_text('loop: loop\n').cycles, [['loop']])

    def test_duplicate_single_colon_target(self):
        r = audit_text('build: a\nbuild: b\n')
        self.assertIn('duplicate_target_rule', [i.code for i in r.issues])

    def test_double_colon_multiple_rules_allowed(self):
        r = audit_text('clean:: a\nclean:: b\n')
        self.assertEqual(r.issues, [])

    def test_mixed_separator_detected(self):
        self.assertIn('mixed_rule_separator', [i.code for i in audit_text('x: a\nx:: b\n').issues])

    def test_phony_without_rule(self):
        self.assertIn('phony_without_rule', [i.code for i in audit_text('.PHONY: missing\n').issues])

    def test_continuations_comments_and_recipe_ignored(self):
        text = 'all: one \\\n two # comment\n\techo recipe: should-not-parse\none:\ntwo:\n'
        r = audit_text(text)
        self.assertEqual((r.targets, r.issues), (3, []))

    def test_variable_and_pattern_rules_skipped(self):
        r = audit_text('X := value\nURL = https://example.invalid/path\n$(TARGET): dep\n%.o: %.c\n')
        self.assertEqual((r.rules, r.targets, r.issues), (0, 0, []))

    def test_file_read_only_and_cli_cycle(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'Makefile'; content = 'a: b\nb: a\n'; p.write_text(content, encoding='utf-8')
            self.assertIn('dependency_cycle', [i.code for i in audit_file(p).issues])
            self.assertEqual(p.read_text(encoding='utf-8'), content)
            result = subprocess.run([sys.executable, str(ROOT / 'make_target_audit.py'), str(p)], capture_output=True, text=True, errors='replace')
            self.assertEqual(result.returncode, 1)
            self.assertNotIn('echo recipe', result.stdout)

if __name__ == '__main__':
    unittest.main()
