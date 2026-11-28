# Make Target Audit

Static analysis for a restricted literal subset of Makefile rules. It finds repeated single-colon targets, mixed `:`/`::` declarations, dependency cycles, and `.PHONY` names without rules. Recipe commands are never executed. Python 3.11+; standard library only.

## Usage

```powershell
python make_target_audit.py .\Makefile
python -m unittest discover -s tests -v
```

The parser handles literal target/prerequisite words and backslash continuations. Variable-expanded targets, pattern rules, includes, escaped whitespace, and full GNU make semantics are outside scope. A repeated `::` target is allowed. Results should be reviewed against the actual make implementation.

Exit codes: `0` no findings, `1` findings, `2` input error.

## License

MIT. See [LICENSE](LICENSE).
