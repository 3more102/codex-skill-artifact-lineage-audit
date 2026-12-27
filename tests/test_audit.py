import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/".agents/skills/artifact-lineage-audit/scripts/audit.py"


def source(a):
    return {"id":a,"kind":"source","parents":[]}


def derived(a,*parents):
    return {"id":a,"kind":"derived","producer":"example-stage","parents":list(parents)}


def manifest(*nodes,**extra):
    return {"schema_version":1,"artifacts":list(nodes),**extra}


class Tests(unittest.TestCase):
    def invoke(self, data, raw=False):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"manifest.json"
            path.write_text(data if raw else json.dumps(data),encoding="utf-8")
            original=path.read_bytes()
            run=subprocess.run([sys.executable,str(CLI),str(path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(run.stderr,"")
            return run.returncode,json.loads(run.stdout),run.stdout

    def invalid(self,data,raw=False):
        code,r,_=self.invoke(data,raw)
        self.assertEqual(code,2)
        self.assertEqual(r["classification"],"invalid_input")

    def graph_error(self,data,issue):
        code,r,_=self.invoke(data)
        self.assertEqual(code,1)
        self.assertIn(issue,[i["code"] for i in r["issues"]])

    def test_chain(self):
        code,r,_=self.invoke(manifest(source("a"),derived("b","a"),derived("c","b"),
                                     required_outputs=["c"],required_ancestry={"c":["a"]}))
        self.assertEqual(code,0)
        self.assertEqual(r["topological_order"],["a","b","c"])
        self.assertEqual(r["required_outputs"]["c"]["ancestry"],["a","b"])

    def test_multiple_sources(self):
        code,r,_=self.invoke(manifest(source("b"),source("a"),derived("c","a","b"),
                                     required_outputs=["c"],required_ancestry={"c":["a","b"]}))
        self.assertEqual(code,0)
        self.assertEqual(r["required_outputs"]["c"]["source_roots"],["a","b"])

    def test_source_required_output(self):
        code,r,_=self.invoke(manifest(source("a"),required_outputs=["a"],required_ancestry={"a":["a"]}))
        self.assertEqual(code,0)
        self.assertEqual(r["required_outputs"]["a"]["source_roots"],["a"])
        self.assertEqual(r["required_outputs"]["a"]["ancestry"],[])

    def test_unreferenced_branch(self):
        code,r,_=self.invoke(manifest(source("a"),derived("b","a"),derived("c","a"),required_outputs=["b"]))
        self.assertEqual(code,3)
        self.assertEqual(r["unreferenced_artifacts"],["c"])

    def test_unreferenced_root(self):
        code,r,_=self.invoke(manifest(source("a"),source("unused"),derived("b","a"),required_outputs=["b"]))
        self.assertEqual(code,3)
        self.assertEqual(r["unreferenced_artifacts"],["unused"])

    def test_missing_ancestry(self):
        self.graph_error(manifest(source("a"),source("b"),derived("c","a"),required_outputs=["c"],required_ancestry={"c":["b"]}),"required_source_absent")

    def test_output_coverage_not_assessed(self):
        code,r,_=self.invoke(manifest(source("a"),source("b")))
        self.assertEqual(code,0)
        self.assertEqual(r["required_output_coverage"],"not_assessed")
        self.assertEqual(r["unreferenced_artifacts"],[])

    def test_multi_output_coverage(self):
        code,r,_=self.invoke(manifest(source("a"),derived("b","a"),derived("c","a"),required_outputs=["b","c"]))
        self.assertEqual(code,0)
        self.assertEqual(r["unreferenced_artifacts"],[])

    def test_missing_parent(self):
        self.graph_error(manifest(derived("b","x")),"unknown_parent")

    def test_self_loop(self):
        self.graph_error(manifest(derived("a","a")),"self_loop")

    def test_cycle(self):
        self.graph_error(manifest(derived("a","b"),derived("b","a")),"cycle_or_cycle_blocked")

    def test_cycle_downstream(self):
        code,r,_=self.invoke(manifest(derived("a","b"),derived("b","a"),derived("c","b"),source("d")))
        self.assertEqual(code,1)
        self.assertEqual(r["issues"][0]["unresolved"],["a","b","c"])
        self.assertNotIn("topological_order",r)

    def test_source_has_parent(self):
        s=source("a");s["parents"]=["b"]
        self.graph_error(manifest(s,source("b")),"source_has_parent")

    def test_derived_no_parent(self):
        self.graph_error(manifest(derived("a")),"derived_missing_parent")

    def test_unknown_output(self):
        self.graph_error(manifest(source("a"),required_outputs=["b"]),"unknown_required_output")

    def test_nonterminal_output(self):
        self.graph_error(manifest(source("a"),derived("b","a"),required_outputs=["a"]),"required_output_not_terminal")

    def test_unknown_required_source(self):
        self.graph_error(manifest(source("a"),required_outputs=["a"],required_ancestry={"a":["x"]}),"unknown_required_source")

    def test_required_non_source(self):
        self.graph_error(manifest(source("a"),derived("b","a"),required_outputs=["b"],required_ancestry={"b":["b"]}),"required_ancestor_not_source")

    def test_duplicate_id(self):
        self.invalid(manifest(source("a"),source("a")))

    def test_duplicate_parent(self):
        self.invalid(manifest(source("a"),derived("b","a","a")))

    def test_duplicate_output(self):
        self.invalid(manifest(source("a"),required_outputs=["a","a"]))

    def test_duplicate_required_source(self):
        self.invalid(manifest(source("a"),required_outputs=["a"],required_ancestry={"a":["a","a"]}))

    def test_ancestry_without_outputs(self):
        self.invalid(manifest(source("a"),required_ancestry={}))

    def test_ancestry_not_required_output(self):
        self.invalid(manifest(source("a"),source("b"),required_outputs=["a"],required_ancestry={"b":["b"]}))

    def test_empty_inventory(self):
        self.invalid(manifest())

    def test_empty_outputs(self):
        self.invalid(manifest(source("a"),required_outputs=[]))

    def test_bad_kind(self):
        n=source("a");n["kind"]="unknown"
        self.invalid(manifest(n))

    def test_missing_producer(self):
        n=derived("a","b");del n["producer"]
        self.invalid(manifest(n))

    def test_source_producer(self):
        n=source("a");n["producer"]="x"
        self.invalid(manifest(n))

    def test_bad_label(self):
        self.invalid(manifest(source("../a")))

    def test_unknown_top_field(self):
        self.invalid(manifest(source("a"),metadata="ignored"))

    def test_boolean_schema(self):
        d=manifest(source("a"));d["schema_version"]=True
        self.invalid(d)

    def test_nan(self):
        self.invalid('{"schema_version":NaN}',raw=True)

    def test_duplicate_json_keys(self):
        self.invalid('{"schema_version":1,"schema_version":1}',raw=True)

    def test_malformed(self):
        self.invalid('{"unfinished":',raw=True)

    def test_oversized(self):
        self.invalid(" "*1000001,raw=True)

    def test_order_invariant(self):
        d1=manifest(source("a"),source("b"),derived("c","a","b"),required_outputs=["c"])
        d2=manifest(derived("c","b","a"),source("b"),source("a"),required_outputs=["c"])
        self.assertEqual(self.invoke(d1)[2],self.invoke(d2)[2])

    def test_inventory_bound(self):
        self.invalid(manifest(*(source("a"+str(i)) for i in range(2001))))

    def test_edges_bound(self):
        roots=[source("a"+str(i)) for i in range(101)]
        children=[derived("b"+str(i),*(r["id"] for r in roots)) for i in range(100)]
        self.invalid(manifest(*roots,*children))

    def test_deep_valid_chain_iterative(self):
        nodes=[source("a0")]+[derived("a"+str(i),"a"+str(i-1)) for i in range(1,1500)]
        code,r,_=self.invoke(manifest(*nodes,required_outputs=["a1499"]))
        self.assertEqual(code,0)
        self.assertEqual(len(r["topological_order"]),1500)

    def test_sample_exact(self):
        code,r,raw=self.invoke((ROOT/"examples/manifest.json").read_text(),raw=True)
        self.assertEqual(code,3)
        self.assertEqual(r["unreferenced_artifacts"],["extra"])
        self.assertEqual(raw,(ROOT/"examples/report.json").read_text())


if __name__=="__main__":
    unittest.main()
