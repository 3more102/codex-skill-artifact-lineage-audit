# Codex Artifact Lineage Audit

An original offline skill for validating declared artifact lineage as a DAG. Detects invalid parent relationships, cycles, missing required terminal outputs or source ancestry, and unused declared branches. It does not build artifacts, read actual artifact paths or authenticate producer declarations.

## Install and use

Copy the full `.agents/skills/artifact-lineage-audit/` folder into the target project's `.agents/skills/` directory. In Codex invoke `$artifact-lineage-audit` with a supplied normalized artifact manifest. See [OpenAI Agent Skills](https://developers.openai.com/codex/skills).

Direct CLI from this repository, Python 3 standard library only:

```sh
python3 .agents/skills/artifact-lineage-audit/scripts/audit.py examples/manifest.json
python3 -m unittest discover -s tests -v
```

Read the bundled [manifest schema and limitations](.agents/skills/artifact-lineage-audit/references/manifest.md). Exit 0: structurally consistent; 1: invalid graph or unmet explicit requirement; 2: malformed input; 3: graph valid but branch review required. If no required terminal outputs are supplied, branch coverage is not assessed. Reports contain only declared non-sensitive labels. A graph pass is not evidence of build reproducibility, authenticity, completeness or actual artifact existence.
