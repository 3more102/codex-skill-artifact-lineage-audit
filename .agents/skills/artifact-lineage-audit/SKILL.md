---
name: artifact-lineage-audit
description: Audit declared artifact manifest parent relationships and producer provenance for graph consistency, expected terminal deliverables, required source ancestry, cycles and unused branches. Use for offline lineage structure review, not build execution or authenticity verification.
---

# Artifact lineage audit

1. Obtain the supplied manifest and confirm its intended artifact inventory, root/source IDs and derived producer IDs. Do not scan folders or invent missing dependencies. Treat all identifiers as labels, not evidence of actual production.
2. Normalize supplied declarations using [manifest format](references/manifest.md), preserving all nodes and edges. Never silently drop disputed edges or convert a derived artifact into a root to make a graph pass. Include expected terminal outputs and required root ancestry only when explicitly established.
3. Execute `python3 <skill-directory>/scripts/audit.py manifest.json`. Review the topological order, root ancestry, declared required-output checks, and branches outside required output ancestry. Do not mistake structurally valid graphs for authenticated provenance.
4. Exit 0 means the declared graph and supplied assertions pass structural checks; exit 1 means an invalid relationship or unmet declared requirement; exit 2 means invalid input; exit 3 means valid graph with unreferenced branches needing review. Without explicit terminal requirements, branch coverage is not assessed; do not claim completeness.
5. Report exact issues and suggest changes only as hypotheses pending evidence. No builds, filesystem traversal, hashes, release or publication actions. Use non-sensitive artifact and producer labels; do not disclose private manifest contents.
