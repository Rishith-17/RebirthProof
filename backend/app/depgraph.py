"""Dependency intelligence: parser-derived graph of paragraphs, data items, condition-names, rules and outputs.

Edges (all derived from the AST; nothing inferred for modules the subset cannot parse):
  PERFORMS      paragraph -> paragraph           (PERFORM statement)
  FALLS_THROUGH paragraph -> next paragraph       (source order; STOP RUN may end execution earlier)
  READS         paragraph -> data item            (operand / condition use)
  WRITES        paragraph -> data item            (MOVE/COMPUTE/ADD/... target, ACCEPT)
  FLOWS_TO      data item -> data item            (value of source influences target in an assignment)
  CONTROLS      data item -> data item            (item tested by a decision that guards an assignment)
  CONTAINS      group -> child item
  CONDITION_OF  condition-name -> data item
  DEFINED_IN    rule -> paragraph ; GOVERNS rule -> data items it reads/writes
  DISPLAYS      data item -> output key           (DISPLAY "KEY=" item)
"""
from __future__ import annotations

import re

import networkx as nx

from .cobol.parser import Program
from .rules import _refs

GRAPH_VERSION = "1"
ASSIGN_KINDS = ("MOVE", "COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE")


def rule_writes(r: dict) -> list[str]:
    """Data items assigned by a rule's actions (from the rule's own statement text)."""
    out = set()
    for a in r["actions"] + r["else_actions"]:
        m = re.match(r"(?:MOVE|ADD|SUBTRACT)\b.*?\b(?:TO|FROM)\s+(.+)$", a) or re.match(r"COMPUTE\s+(.+?)\s*=", a)
        if m:
            out |= {x.split()[0] for x in m.group(1).split(",")}
    if r["kind"] == "calculation" and r["formula"]:
        out |= {x.split()[0] for x in r["formula"].split("=")[0].split(",")}
    return sorted(out)


def _targets(s: dict) -> list[str]:
    k = s["k"]
    if k == "MOVE":
        return [d["name"] for d in s["dst"]]
    if k in ASSIGN_KINDS:
        return [t["ref"]["name"] for t in s["targets"]]
    if k == "ACCEPT":
        return [s["ref"]["name"]]
    return []


def _sources(s: dict) -> set[str]:
    k = s["k"]
    if k == "MOVE":
        return _refs(s["src"], set())
    if k == "COMPUTE":
        return _refs(s["expr"], set())
    if k in ("ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
        src = _refs([s["srcs"], s.get("operand2")], set())
        if not s["giving"]:
            src |= {t["ref"]["name"] for t in s["targets"]}
        return src
    return set()


def build(prog: Program, rules: list[dict], path: str) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for it in prog.items.values():
        g.add_node(f"data:{it.name}", kind="data", label=it.name, line=it.line, pic=it.pic, category=it.category)
        if it.parent:
            g.add_edge(f"data:{it.parent}", f"data:{it.name}", kind="CONTAINS")
    for c, (f, _) in prog.condition_names.items():
        g.add_node(f"cond:{c}", kind="condition", label=c, line=prog.cname_lines.get(c))
        g.add_edge(f"cond:{c}", f"data:{f}", kind="CONDITION_OF")
    names = [p["name"] for p in prog.paragraphs]
    for i, p in enumerate(prog.paragraphs):
        g.add_node(f"para:{p['name']}", kind="paragraph", label=p["name"], line=p["loc"][0], end_line=p["loc"][1])
        if i + 1 < len(names):
            g.add_edge(f"para:{p['name']}", f"para:{names[i + 1]}", kind="FALLS_THROUGH")

    def data_or_cond(n):
        if n in prog.condition_names:
            return f"data:{prog.condition_names[n][0]}"
        return f"data:{n}" if n in prog.items else None

    last_move: dict[str, str] = {}  # display buffer -> field last MOVEd into it (source order)

    def walk(stmts, para, guards):
        for s in stmts:
            if s["k"] == "MOVE" and s["src"]["k"] == "ref":
                for d in s["dst"]:
                    last_move[d["name"]] = s["src"]["name"]
            line = s["loc"][0]
            if s["k"] == "PERFORM" and s["target"]:
                g.add_edge(f"para:{para}", f"para:{s['target']}", kind="PERFORMS", line=line)
            cond_refs = set()
            for key in ("cond", "until"):
                if s.get(key):
                    cond_refs |= _refs(s[key], set())
            for w in s.get("whens") or []:
                cond_refs |= _refs(w["cond"], set())
            if s.get("subject"):
                cond_refs |= _refs(s["subject"], set())
            reads = _sources(s) | cond_refs | (_refs(s["items"], set()) if s["k"] == "DISPLAY" else set())
            for r in reads:
                n = data_or_cond(r)
                if n:
                    g.add_edge(f"para:{para}", n, kind="READS", line=line)
            tg = _targets(s)
            for t in tg:
                g.add_edge(f"para:{para}", f"data:{t}", kind="WRITES", line=line)
                for src in _sources(s):
                    n = data_or_cond(src)
                    if n and n != f"data:{t}":
                        g.add_edge(n, f"data:{t}", kind="FLOWS_TO", line=line)
                for gd in guards:
                    n = data_or_cond(gd)
                    if n and n != f"data:{t}":
                        g.add_edge(n, f"data:{t}", kind="CONTROLS", line=line)
            if s["k"] == "DISPLAY" and len(s["items"]) == 2 and s["items"][0]["k"] == "str" \
                    and s["items"][0]["v"].endswith("=") and s["items"][1]["k"] == "ref":
                key = s["items"][0]["v"][:-1]
                g.add_node(f"out:{key}", kind="output", label=key, line=line)
                buf = s["items"][1]["name"]
                g.add_edge(f"data:{buf}", f"out:{key}", kind="DISPLAYS", line=line)
                if buf in last_move and prog.items[buf].category == "edited":
                    g.add_edge(f"data:{last_move[buf]}", f"out:{key}", kind="DISPLAYS", line=line, via=buf)
            inner = guards | cond_refs
            for key in ("then", "else", "body"):
                walk(s.get(key) or [], para, inner)
            for w in s.get("whens") or []:
                walk(w["body"], para, inner)
            if s.get("other"):
                walk(s["other"]["body"], para, inner)

    for p in prog.paragraphs:
        walk(p["body"], p["name"], set())
    for r in rules:
        rid = f"rule:{r['rule_id']}"
        writes = rule_writes(r)
        g.add_node(rid, kind="rule", label=r["rule_id"], line=r["evidence"]["start_line"], writes=writes,
                   end_line=r["evidence"]["end_line"], condition=r["condition"] or r["formula"],
                   criticality=r["criticality"])
        if r["paragraph"]:
            g.add_edge(rid, f"para:{r['paragraph']}", kind="DEFINED_IN")
        for f in r["fields"]:
            n = data_or_cond(f)
            if n:
                g.add_edge(rid, n, kind="GOVERNS")
    for n, d in g.nodes(data=True):
        d.setdefault("file", path)
    return g


def to_json(g: nx.MultiDiGraph) -> dict:
    return {"version": GRAPH_VERSION,
            "nodes": [{"id": n, **d} for n, d in g.nodes(data=True)],
            "edges": [{"source": u, "target": v, **d} for u, v, d in g.edges(data=True)],
            "stats": {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(),
                      "by_kind": _count(d["kind"] for _, d in g.nodes(data=True)),
                      "edge_kinds": _count(d["kind"] for _, _, d in g.edges(data=True))}}


def _count(xs):
    out: dict[str, int] = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


IMPACT_EDGES = {"FLOWS_TO", "CONTROLS", "DISPLAYS", "WRITES", "PERFORMS", "CONTAINS", "CONDITION_OF"}


def impact(g: nx.MultiDiGraph, node: str, depth: int = 12) -> dict:
    """Downstream: what can change if `node` changes. Upstream: what `node` depends on."""
    if node not in g:
        raise KeyError(node)
    data_flow = nx.DiGraph()
    for u, v, d in g.edges(data=True):
        k = d["kind"]
        if k in ("FLOWS_TO", "CONTROLS") and g.nodes[v].get("category") == "edited":
            continue  # edited display buffers are reused for many outputs; DISPLAYS edges resolve their source
        if k in ("FLOWS_TO", "CONTROLS", "DISPLAYS"):
            data_flow.add_edge(u, v, kind=k)
        elif k == "CONTAINS":  # group change affects children and child change affects group
            data_flow.add_edge(u, v, kind=k)
            data_flow.add_edge(v, u, kind=k)
        elif k == "CONDITION_OF":
            data_flow.add_edge(v, u, kind=k)  # field change affects its condition-names
    kind = g.nodes[node]["kind"]
    seeds = {node}
    if kind == "paragraph":  # changing a paragraph affects everything it writes and calls
        seeds |= {v for _, v, d in g.out_edges(node, data=True) if d["kind"] in ("WRITES", "PERFORMS")}
    if kind == "rule":  # a rule change affects what its actions assign (or, for pure conditions, what it reads)
        w = {f"data:{x}" for x in g.nodes[node].get("writes", []) if f"data:{x}" in g}
        seeds |= w or {v for _, v, d in g.out_edges(node, data=True) if d["kind"] == "GOVERNS"}
    down = set()
    for s in seeds:
        if s in data_flow:
            down |= set(nx.single_source_shortest_path_length(data_flow, s, cutoff=depth))
    down |= seeds
    up = set()
    if node in data_flow:
        up = set(nx.single_source_shortest_path_length(data_flow.reverse(copy=False), node, cutoff=depth)) - {node}
    rules = sorted({u for u, v, d in g.edges(data=True) if d["kind"] == "GOVERNS" and v in down and u != node})
    paras_writing = sorted({u for u, v, d in g.edges(data=True) if d["kind"] in ("WRITES", "READS") and v in down
                            and g.nodes[u]["kind"] == "paragraph"})
    pick = lambda ns, k: sorted(n for n in ns if g.nodes[n]["kind"] == k)  # noqa: E731
    return {"node": node, "kind": kind,
            "downstream": {"data": pick(down - {node}, "data"), "outputs": pick(down, "output"),
                           "conditions": pick(down, "condition"), "rules": rules, "paragraphs": paras_writing},
            "upstream": {"data": pick(up, "data"), "conditions": pick(up, "condition"),
                         "paragraphs": sorted({u for u, v, d in g.edges(data=True) if d["kind"] == "WRITES" and v == node}),
                         "callers": sorted({u for u, v, d in g.in_edges(node, data=True) if d["kind"] == "PERFORMS"})},
            "method": "reachability over FLOWS_TO/CONTROLS/DISPLAYS/CONTAINS/CONDITION_OF edges (static, may "
                      "over-approximate: every syntactic path counts)"}


def migration_order(g: nx.MultiDiGraph) -> list[str]:
    """Paragraph order for incremental migration: callees before callers (PERFORM DAG); cycles kept together."""
    pg = nx.DiGraph()
    for n, d in g.nodes(data=True):
        if d["kind"] == "paragraph":
            pg.add_node(n)
    for u, v, d in g.edges(data=True):
        if d["kind"] == "PERFORMS":
            pg.add_edge(u, v)
    cond = nx.condensation(pg)
    order = []
    for c in reversed(list(nx.topological_sort(cond))):
        order.extend(sorted(cond.nodes[c]["members"], key=lambda n: g.nodes[n]["line"]))
    return [n.split(":", 1)[1] for n in order]


def unreferenced(g: nx.MultiDiGraph) -> dict:
    data = [n for n, d in g.nodes(data=True) if d["kind"] == "data" and d["category"] != "group"]
    used = {v for _, v, d in g.edges(data=True) if d["kind"] in ("READS", "WRITES")}
    used |= {u for u, _, d in g.edges(data=True) if d["kind"] == "CONTAINS" and u in used}
    unused = sorted(n for n in data if n not in used and not any(
        g.nodes[u]["kind"] == "data" and u in used for u, _, d in g.in_edges(n, data=True) if d["kind"] == "CONTAINS"))
    paras = [n for n, d in g.nodes(data=True) if d["kind"] == "paragraph"]
    first = min(paras, key=lambda n: g.nodes[n]["line"]) if paras else None
    performed = {v for _, v, d in g.edges(data=True) if d["kind"] == "PERFORMS"}
    return {"data_items_never_read_or_written": unused,
            "paragraphs_only_reached_by_fall_through": sorted(n for n in paras if n not in performed and n != first)}
