# Manifest version 1

The object contains exactly required keys `schema_version` (integer 1), `artifacts` (array), and optional `required_outputs` (array), `required_ancestry` (object).

Each artifact is exactly one of:

- Source: `{"id":"raw","kind":"source","parents":[]}`. No producer label; structural root only.
- Derived: `{"id":"report","kind":"derived","producer":"analysis-stage","parents":["raw"]}`. Nonempty unique existing parent IDs; producer is a declared label, not identity or signature verification.

IDs and producer labels are 1–128 ASCII letters/digits/underscore/hyphen/dot (first character alphanumeric/underscore; no filesystem semantics). All IDs are exact and case-sensitive. Duplicate IDs, parent refs, self-loop/cycle, unknown parent, source with parent, or derived without parent are rejected. Multiple independent source roots and shared ancestors are supported.

Optional `required_outputs` contains unique declared artifact IDs expected to be terminal (no declared children). It must contain at least one ID if present. A root may itself be required terminal if it has no children. For each required output, compute all transitive ancestors; a source output includes itself in source ancestry. Report any declared node outside the union of required outputs and their ancestors as an unreferenced branch needing review (not necessarily a defect). When required_outputs is absent, only graph topology is assessed, and terminal-coverage review is explicitly not assessed.

Optional `required_ancestry` maps required output IDs to nonempty unique source IDs that must occur among each output's transitive source roots. It requires explicit required_outputs. A valid graph with missing specified ancestry fails. Extra roots are reported but not prohibited. All references are exact declarations. Unknown/non-source required ancestry is not silently discarded.

Limits: 1 MB JSON file, 2,000 nodes, 10,000 parent edges, 128 expected outputs. No floats/nonfinite, duplicate object keys, unexpected keys, unsupported root or malformed labels. Invalid schema exits 2; invalid graph/requirement exits 1; valid graph with outside branches exits 3; otherwise exit 0. No graph results are emitted for malformed or cyclic evidence. Deterministic order uses lexicographic choices among ready nodes.

No content or paths are opened besides the explicit manifest; no hash, signature, build, completeness, semantic, timestamp or authenticity validation. Missing information cannot be reconstructed. Labels appear in reports; supply only non-sensitive labels.
