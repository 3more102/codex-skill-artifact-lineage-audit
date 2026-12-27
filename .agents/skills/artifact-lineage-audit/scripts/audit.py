#!/usr/bin/env python3
"""Audit a supplied graph declaration without reading actual artifacts."""
import argparse
import heapq
import json
import os
import re
import stat
import sys
from collections import defaultdict

MAX_BYTES=1_000_000
MAX_NODES=2_000
MAX_EDGES=10_000
MAX_OUTPUTS=128
LABEL=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z")


class Invalid(ValueError):
    pass


def pairs(items):
    obj={}
    for key,value in items:
        if key in obj:
            raise Invalid("duplicate JSON object key")
        obj[key]=value
    return obj


def reject_number(_):
    raise Invalid("floating/nonfinite numbers are not supported")


def integer(raw):
    if len(raw)>8:
        raise Invalid("integer token too long")
    return int(raw)


def load(path):
    fd=os.open(path,os.O_RDONLY|getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise Invalid("expected a regular file")
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise Invalid("input exceeds byte limit")
    return json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,
                      parse_int=integer,parse_float=reject_number,parse_constant=reject_number)


def label(value):
    if not isinstance(value,str) or LABEL.fullmatch(value) is None:
        raise Invalid("invalid identifier or producer label")
    return value


def list_of_labels(value,minimum,maximum):
    if not isinstance(value,list) or not minimum<=len(value)<=maximum:
        raise Invalid("invalid identifier array size/type")
    labels=[label(x) for x in value]
    if len(set(labels))!=len(labels):
        raise Invalid("duplicate identifier in array")
    return labels


def parse(doc):
    if not isinstance(doc,dict) or not {"schema_version","artifacts"}<=set(doc) or set(doc)-{"schema_version","artifacts","required_outputs","required_ancestry"}:
        raise Invalid("unexpected or missing manifest fields")
    if type(doc["schema_version"]) is not int or doc["schema_version"]!=1:
        raise Invalid("unsupported schema version")
    artifacts=doc["artifacts"]
    if not isinstance(artifacts,list) or not 1<=len(artifacts)<=MAX_NODES:
        raise Invalid("invalid artifact inventory size/type")
    nodes={}
    edges=0
    for item in artifacts:
        if not isinstance(item,dict) or item.get("kind") not in ("source","derived"):
            raise Invalid("invalid artifact kind")
        kind=item["kind"]
        expected={"id","kind","parents"}|({"producer"} if kind=="derived" else set())
        if set(item)!=expected:
            raise Invalid("unexpected or missing artifact fields")
        aid=label(item["id"])
        if aid in nodes:
            raise Invalid("duplicate artifact ID")
        parents=list_of_labels(item["parents"],0,MAX_NODES)
        edges+=len(parents)
        if edges>MAX_EDGES:
            raise Invalid("parent edge limit exceeded")
        if kind=="derived":
            label(item["producer"])
        nodes[aid]=item
    outputs=list_of_labels(doc["required_outputs"],1,MAX_OUTPUTS) if "required_outputs" in doc else None
    required=doc.get("required_ancestry",{})
    if not isinstance(required,dict) or len(required)>MAX_OUTPUTS:
        raise Invalid("invalid required ancestry object")
    if "required_ancestry" in doc and outputs is None:
        raise Invalid("required ancestry needs explicit outputs")
    for output,roots in required.items():
        label(output)
        if output not in outputs:
            raise Invalid("required ancestry key is not a required output")
        required[output]=list_of_labels(roots,1,MAX_NODES)
    return nodes,outputs,required,edges


def audit(doc):
    nodes,outputs,required,edges=parse(doc)
    children=defaultdict(set)
    degree={}
    issues=[]
    def issue(code,artifact,reference=None):
        item={"code":code,"artifact":artifact}
        if reference is not None:
            item["reference"]=reference
        issues.append(item)
    for aid,item in nodes.items():
        parents=item["parents"]
        degree[aid]=len(parents)
        if item["kind"]=="source" and parents:
            issue("source_has_parent",aid)
        if item["kind"]=="derived" and not parents:
            issue("derived_missing_parent",aid)
        for parent in parents:
            if parent not in nodes:
                issue("unknown_parent",aid,parent)
            elif parent==aid:
                issue("self_loop",aid,parent)
            else:
                children[parent].add(aid)
    for output in outputs or []:
        if output not in nodes:
            issue("unknown_required_output",output)
        elif children[output]:
            issue("required_output_not_terminal",output)
    for output,roots in required.items():
        for root in roots:
            if root not in nodes:
                issue("unknown_required_source",output,root)
            elif nodes[root]["kind"]!="source":
                issue("required_ancestor_not_source",output,root)
    def sorted_issues():
        return sorted(issues,key=lambda x:(x["code"],x["artifact"],x.get("reference","")))
    if issues:
        return {"classification":"invalid_graph","issues":sorted_issues()},1
    ready=[aid for aid,count in degree.items() if count==0]
    heapq.heapify(ready)
    order=[]
    while ready:
        aid=heapq.heappop(ready)
        order.append(aid)
        for child in children[aid]:
            degree[child]-=1
            if degree[child]==0:
                heapq.heappush(ready,child)
    if len(order)!=len(nodes):
        # Unresolved includes nodes downstream of cycles, not all cycle members.
        return {"classification":"invalid_graph","issues":[{"code":"cycle_or_cycle_blocked","unresolved":sorted(set(nodes)-set(order))}]},1
    roots=sorted(aid for aid,item in nodes.items() if item["kind"]=="source")
    terminals=sorted(aid for aid in nodes if not children[aid])
    reviews=[]
    covered=set()
    per_output={}
    for output in sorted(outputs or []):
        seen=set()
        pending=[output]
        while pending:
            aid=pending.pop()
            if aid in seen:
                continue
            seen.add(aid)
            pending.extend(nodes[aid]["parents"])
        covered.update(seen)
        source_roots=sorted(aid for aid in seen if nodes[aid]["kind"]=="source")
        missing=sorted(set(required.get(output,[]))-set(source_roots))
        for root in missing:
            issue("required_source_absent",output,root)
        per_output[output]={"ancestry":sorted(seen-{output}), "source_roots":source_roots,
                            "required_sources":sorted(required.get(output,[])), "missing_required_sources":missing}
    if outputs is not None:
        reviews=sorted(set(nodes)-covered)
    code=1 if issues else 3 if reviews else 0
    return {"classification":"unmet_requirements" if issues else "branch_review" if reviews else "structurally_consistent",
            "artifact_count":len(nodes),"edge_count":edges,"roots":roots,"terminals":terminals,
            "topological_order":order,"required_output_coverage":"assessed" if outputs is not None else "not_assessed",
            "required_outputs":per_output,"unreferenced_artifacts":reviews,"issues":sorted_issues(),
            "limitation":"Manifest declarations only; no artifact/content/build/authenticity verification."},code


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    args=parser.parse_args()
    try:
        report,code=audit(load(args.manifest))
    except Invalid as exc:
        report,code={"classification":"invalid_input","reason":str(exc)},2
    except (OSError,UnicodeError,ValueError,RecursionError):
        report,code={"classification":"invalid_input","reason":"cannot read bounded JSON manifest"},2
    print(json.dumps(report,sort_keys=True,indent=2,ensure_ascii=True))
    return code


if __name__=="__main__":
    sys.exit(main())
