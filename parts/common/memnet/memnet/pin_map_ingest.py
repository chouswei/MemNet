"""Path-B PinMapIngest engine (MN-REQ-11 / MN-REQ-12.7 / #31).

The engine *builds* a bounded NODE|EDGE pin map from SysML text using stable
locators (path=, qname=). Client ``NEW`` is illegal for source pins. Wire =
GQL only. One domain ships: Sysml (catalog snap uses it). The codebase, PCBA
and skills/rules engines were removed in 1.0 (#375).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from memnet.config import DEFAULT_INGEST_MAX_EDGES, DEFAULT_INGEST_MAX_NODES
from memnet.exceptions import MemNetError
from memnet.gql import _emit_props
from memnet.id_allocator import IdAllocator
from memnet.mutate_gate import MutateGate

# Module-level: Path-B domain engine (MN-REQ-11).
IMPLEMENTED_SYSML = True
IMPLEMENTED = True  # the Path-B SysML engine is available

_NEW_TOKEN = re.compile(
    r"""(?:id\s*:\s*['\"]NEW['\"]|\[\s*NEW\s\]|\bid\s*=\s*NEW\b)""",
    re.IGNORECASE,
)

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"//.*?$", re.MULTILINE)

# Structural defs we promote to pin kinds (bounded selective projection).
_DEF_HEAD = re.compile(
    r"^[ \t]*(?:(?:public|private|protected|abstract|override|readonly)\s+)*"
    r"(?P<kw>"
    r"package|"
    r"part\s+def|requirement\s+def|port\s+def|item\s+def|"
    r"connection\s+def|interface\s+def|action\s+def|state\s+def|"
    r"verification\s+def|view\s+def|viewpoint\s+def|link\s+def|"
    r"part|port|requirement|item|connection|link"
    r")\s+(?P<name>[A-Za-z_][\w]*)",
    re.MULTILINE,
)

_REQ_ID_ATTR = re.compile(
    r'attribute\s+requirementId\s*:\s*String\s*=\s*["\']([^"\']+)["\']',
    re.IGNORECASE,
)

_SATISFY = re.compile(
    r"\bsatisfy\s+((?:[A-Za-z_][\w]*::)*[A-Za-z_][\w]*)",
)

_TYPE_AFTER = re.compile(r"^\s*:\s*([A-Za-z_][\w]*)")
_END_TYPED = re.compile(
    r"\bend\s+(?:port\s+)?[A-Za-z_][\w]*\s*:\s*([A-Za-z_][\w]*)",
)
_END_CONNECT = re.compile(
    r"\bend\s+(?:port\s+)?[A-Za-z_][\w]*\s*::>\s*([A-Za-z_][\w.]*)",
)
_CONNECT_STMT = re.compile(
    r"\bconnect\s+([A-Za-z_][\w.]*)\s+to\s+([A-Za-z_][\w.]*)",
)
_CON_KIND_ENUM: dict[str, str] = {
    "connection def": "connectionDef",
    "connection": "connectionUsage",
    "link def": "linkUsage",
    "link": "linkUsage",
}

_KIND_FOR_KW: dict[str, str] = {
    "package": "PKG",
    "part def": "PRT",
    "part": "PRT",
    "requirement def": "REQ",
    "requirement": "REQ",
    "port def": "POR",
    "port": "POR",
    "item def": "PRT",
    "item": "PRT",
    "connection def": "CON",
    "connection": "CON",
    "link def": "CON",
    "link": "CON",
    "interface def": "PRT",
    "action def": "PRT",
    "state def": "PRT",
    "verification def": "PRT",
    "view def": "PRT",
    "viewpoint def": "PRT",
}


@dataclass
class IngestResult:
    """Outcome of a Path-B ingest commit (or dry-run projection)."""

    domain: str
    gql_lines: list[str]
    node_ids: list[str] = field(default_factory=list)
    edge_ids: list[str] = field(default_factory=list)
    anchors: list[str] = field(default_factory=list)
    committed: bool = False

    @property
    def node_count(self) -> int:
        return len(self.node_ids)

    @property
    def edge_count(self) -> int:
        return len(self.edge_ids)


def reject_client_new(lines: Sequence[str]) -> None:
    """MN-REQ-11.16 — pin-map ingest SHALL NOT accept client NEW for source pins."""
    for i, line in enumerate(lines, start=1):
        if _NEW_TOKEN.search(line):
            raise MemNetError(
                "new_illegal",
                f"pin-map ingest rejects client NEW (line {i})",
                example="use locator-derived ground ids (path=, qname=)",
            )


def _strip_comments(text: str) -> str:
    text = _BLOCK_COMMENT.sub(" ", text)
    return _LINE_COMMENT.sub(" ", text)


def _norm_kw(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip().lower())


class PinMapIngestBase:
    """Shared Path-B ingest interface (SysML nest: PinMapIngestBase)."""

    domain: str = ""
    implemented: bool = False

    def project(self, *_args, **_kwargs) -> IngestResult:
        raise MemNetError(
            "not_implemented",
            f"{type(self).__name__} Path-B ingest is not shipped yet "
            f"(domain={self.domain!r}); seed via add / seed_lines",
        )

    def ingest(self, session, *_args, **_kwargs) -> IngestResult:
        result = self.project(*_args, **_kwargs)
        return self.commit(session, result)

    def commit(self, session, result: IngestResult) -> IngestResult:
        reject_client_new(result.gql_lines)
        if not result.gql_lines:
            raise MemNetError("empty_ingest", "no pins projected from artefact")
        node_lines = [
            ln
            for ln in result.gql_lines
            if ln.lstrip().upper().startswith("CREATE") and "-[" not in ln
        ]
        edge_lines = [
            ln
            for ln in result.gql_lines
            if ln.lstrip().upper().startswith("MATCH") or "-[" in ln.lstrip()[:40]
        ]
        gate = MutateGate(session)
        batch = node_lines + edge_lines
        if batch:
            gate.apply(batch, mode="add", allow_new_relation=True)
        result.committed = True
        return result


class PinMapIngest_Sysml(PinMapIngestBase):
    """Selective SysML v2 .sysml → PKG|PRT|REQ|POR|CON pins (first shipped engine)."""

    domain = "sysml"
    implemented = IMPLEMENTED_SYSML

    def project(
        self,
        path: str | Path,
        *,
        max_nodes: int = DEFAULT_INGEST_MAX_NODES,
        max_edges: int = DEFAULT_INGEST_MAX_EDGES,
        max_files: int = 64,
        root: str | Path | None = None,
    ) -> IngestResult:
        if not self.implemented:
            return super().project()
        nodes, edges, _root_path = project_sysml_parts(
            path,
            max_nodes=max_nodes,
            max_edges=max_edges,
            max_files=max_files,
            root=root,
        )
        gql = _nodes_edges_to_gql(nodes, edges)
        reject_client_new(gql)
        node_ids = [n.get("qname") or n.get("name") or "" for n in nodes]
        edge_ids = [e[2] for e in edges]
        anchors = node_ids[:8]
        return IngestResult(
            domain=self.domain,
            gql_lines=gql,
            node_ids=node_ids,
            edge_ids=edge_ids,
            anchors=anchors,
        )


def get_engine(domain: str) -> PinMapIngestBase:
    """Resolve a Path-B engine by domainVariant name (only ``sysml`` ships)."""
    key = domain.strip().lower().replace("-", "").replace("_", "")
    if key == "sysml":
        return PinMapIngest_Sysml()
    raise MemNetError(
        "bad_domain",
        f"unknown PinMapIngest domain {domain!r}",
        example="sysml",
    )


def ingest_sysml(
    session,
    path: str | Path,
    *,
    max_nodes: int = DEFAULT_INGEST_MAX_NODES,
    max_edges: int = DEFAULT_INGEST_MAX_EDGES,
    max_files: int = 64,
    root: str | Path | None = None,
    dry_run: bool = False,
) -> IngestResult:
    """Convenience: project (+ optionally commit) SysML Path-B pins."""
    eng = PinMapIngest_Sysml()
    result = eng.project(
        path,
        max_nodes=max_nodes,
        max_edges=max_edges,
        max_files=max_files,
        root=root,
    )
    if dry_run:
        return result
    return eng.commit(session, result)


# ---------------------------------------------------------------------------
# SysML projection helpers
# ---------------------------------------------------------------------------


def project_sysml_parts(
    path: str | Path,
    *,
    max_nodes: int = DEFAULT_INGEST_MAX_NODES,
    max_edges: int = DEFAULT_INGEST_MAX_EDGES,
    max_files: int = 64,
    root: str | Path | None = None,
    satisfy_events: list[tuple[str, str]] | None = None,
) -> tuple[list[dict[str, str]], list[tuple[str, str, str, str]], Path]:
    """Project SysML pins as locator-property records (not a store key)."""
    path_p = Path(path)
    files = _collect_sysml_files(path_p, max_files=max_files)
    if not files:
        raise MemNetError("no_artefact", f"no .sysml files under {path}")
    root_path = Path(root).resolve() if root else _infer_root(files, path_arg=path_p)
    alloc = IdAllocator()
    nodes: list[dict[str, str]] = []
    edges: list[tuple[str, str, str, str]] = []
    name_index: dict[str, str] = {}
    qname_index: dict[str, str] = {}
    for fpath in files:
        rel = _rel_path(fpath, root_path)
        _project_sysml_file(
            fpath,
            rel_path=rel,
            alloc=alloc,
            nodes=nodes,
            edges=edges,
            name_index=name_index,
            qname_index=qname_index,
            max_nodes=max_nodes,
            max_edges=max_edges,
            satisfy_events=satisfy_events,
        )
    _budget_over(nodes, max_nodes, edges, max_edges)
    return nodes, edges, root_path


def _collect_sysml_files(path: str | Path, *, max_files: int) -> list[Path]:
    p = Path(path)
    if not p.exists():
        raise MemNetError("no_artefact", f"path not found: {path}")
    if p.is_file():
        if p.suffix.lower() != ".sysml":
            raise MemNetError("bad_artefact", f"expected .sysml file, got {p.name}")
        return [p.resolve()]
    files = sorted(x.resolve() for x in p.rglob("*.sysml") if x.is_file())
    if len(files) > max_files:
        raise MemNetError(
            "ingest_budget",
            f"too many .sysml files ({len(files)} > max_files={max_files})",
        )
    return files


def _infer_root(files: Sequence[Path], *, path_arg: Path | None = None) -> Path:
    if path_arg is not None and path_arg.is_dir():
        return path_arg.resolve()
    if len(files) == 1:
        return files[0].parent
    import os

    try:
        return Path(os.path.commonpath([str(f.parent) for f in files]))
    except ValueError:
        return files[0].parent


def _rel_path(fpath: Path, root: Path) -> str:
    try:
        return fpath.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return fpath.name


def _edge_id_from_gql(line: str) -> str | None:
    m = re.search(
        r"-\[:\w+[^\]]*\{[^}]*\bid:\s*'([^']+)'",
        line,
    )
    return m.group(1) if m else None


def _project_sysml_file(
    fpath: Path,
    *,
    rel_path: str,
    alloc: IdAllocator,
    nodes: list[dict[str, str]],
    edges: list[tuple[str, str, str, str]],
    name_index: dict[str, str],
    qname_index: dict[str, str],
    max_nodes: int,
    max_edges: int,
    satisfy_events: list[tuple[str, str]] | None = None,
) -> None:
    text = _strip_comments(fpath.read_text(encoding="utf-8", errors="replace"))
    # Event stream: def heads, braces, requirementId, satisfy.
    # Anonymous braces (e.g. #derivation connection {…}) must not corrupt nest.
    pending_con: list[tuple[str, str, str]] = []  # nid, type_name, body
    stack: list[tuple[str, str, str, int]] = []  # kind, name, id, depth
    depth = 0
    pending_push: tuple[str, str, str] | None = None
    events: list[tuple[int, str, re.Match[str]]] = []

    for m in _DEF_HEAD.finditer(text):
        events.append((m.start(), "def", m))
    for m in _REQ_ID_ATTR.finditer(text):
        events.append((m.start(), "reqid", m))
    for m in _SATISFY.finditer(text):
        events.append((m.start(), "sat", m))
    for m in re.finditer(r"[{}]", text):
        events.append((m.start(), "brace", m))
    events.sort(key=lambda e: (e[0], 0 if e[1] != "brace" else 1))

    for _pos, kind, m in events:
        if kind == "brace":
            ch = m.group(0)
            if ch == "{":
                depth += 1
                if pending_push is not None:
                    k0, name0, nid0 = pending_push
                    stack.append((k0, name0, nid0, depth))
                    pending_push = None
            else:
                while stack and stack[-1][3] == depth:
                    stack.pop()
                depth = max(0, depth - 1)
            continue

        if kind == "reqid":
            rid_val = m.group(1)
            if stack and stack[-1][0] == "REQ":
                _set_node_field(nodes, stack[-1][2], "requirementId", rid_val)
                new_id = alloc.allocate_from_locator("REQ", rid_val)
                if new_id != stack[-1][2]:
                    _retarget_node_id(
                        nodes,
                        edges,
                        name_index,
                        qname_index,
                        old_id=stack[-1][2],
                        new_id=new_id,
                    )
                    k0, name0, _, d0 = stack[-1]
                    stack[-1] = (k0, name0, new_id, d0)
            continue

        if kind == "sat":
            if not stack:
                continue
            target = m.group(1)
            src_id = stack[-1][2]
            leaf = target.split("::")[-1]
            dst_id = qname_index.get(target) or name_index.get(leaf)
            if dst_id and src_id != dst_id:
                eid = alloc.allocate_from_locator("E", f"sat_{src_id}_{dst_id}")
                if (eid, src_id, "satisfies", dst_id) not in edges:
                    _edge_budget_check(edges, max_edges)
                    edges.append((eid, src_id, "satisfies", dst_id))
            elif satisfy_events is not None and not dst_id:
                src_qname = next(
                    (n.get("qname") or "" for n in nodes if n.get("id") == src_id),
                    "",
                )
                if src_qname:
                    satisfy_events.append((src_qname, target))
            continue

        # def
        kw = _norm_kw(m.group("kw"))
        name = m.group("name")
        pin_kind = _KIND_FOR_KW.get(kw)
        if not pin_kind:
            continue
        if len(nodes) >= max_nodes:
            raise MemNetError(
                "ingest_budget",
                f"pin budget exceeded (max_nodes={max_nodes})",
            )
        parent_q = "::".join(s[1] for s in stack) if stack else ""
        qname = f"{parent_q}::{name}" if parent_q else name
        nid = alloc.allocate_from_locator(pin_kind, qname)
        fields = {
            "id": nid,
            "_kind": pin_kind,
            "name": name,
            "qname": qname,
            "path": rel_path,
            "sysml_kind": kw.replace(" ", "_"),
            "recycle": "persistent",
        }
        kind_enum = _CON_KIND_ENUM.get(kw, "")
        if kind_enum:
            fields["kind"] = kind_enum
        nodes.append(fields)
        name_index[name] = nid
        qname_index[qname] = nid
        if stack:
            parent_id = stack[-1][2]
            eid = alloc.allocate_from_locator("E", f"contains_{parent_id}_{nid}")
            _edge_budget_check(edges, max_edges)
            edges.append((eid, parent_id, "contains", nid))
        after = text[m.end() :]
        type_m = _TYPE_AFTER.match(after)
        type_name = type_m.group(1) if type_m else ""
        body = _extract_brace_body(after)
        if pin_kind == "CON":
            pending_con.append((nid, type_name, body or ""))
        brace_i = after.find("{")
        semi_i = after.find(";")
        if brace_i >= 0 and (semi_i < 0 or brace_i < semi_i):
            pending_push = (pin_kind, name, nid)
        else:
            pending_push = None

    _emit_con_relations(
        pending_con,
        text=text,
        nodes=nodes,
        edges=edges,
        name_index=name_index,
        qname_index=qname_index,
        alloc=alloc,
        max_nodes=max_nodes,
        max_edges=max_edges,
    )


def _set_node_field(nodes: list[dict[str, str]], nid: str, key: str, value: str) -> None:
    for n in nodes:
        if n["id"] == nid:
            n[key] = value
            return


def _retarget_node_id(
    nodes: list[dict[str, str]],
    edges: list[tuple[str, str, str, str]],
    name_index: dict[str, str],
    qname_index: dict[str, str],
    *,
    old_id: str,
    new_id: str,
) -> None:
    for n in nodes:
        if n["id"] == old_id:
            n["id"] = new_id
            break
    for i, (eid, src, rel, dst) in enumerate(edges):
        src2 = new_id if src == old_id else src
        dst2 = new_id if dst == old_id else dst
        edges[i] = (eid, src2, rel, dst2)
    for d in (name_index, qname_index):
        for k, v in list(d.items()):
            if v == old_id:
                d[k] = new_id


def _extract_brace_body(after: str) -> str | None:
    brace_i = after.find("{")
    semi_i = after.find(";")
    if brace_i < 0 or (semi_i >= 0 and semi_i < brace_i):
        return None
    depth = 0
    for j, ch in enumerate(after[brace_i:], start=brace_i):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return after[brace_i + 1 : j]
    return after[brace_i + 1 :]


def _append_sysml_edge(
    edges: list[tuple[str, str, str, str]],
    alloc: IdAllocator,
    src_id: str,
    rel: str,
    dst_id: str,
    *,
    max_edges: int,
) -> None:
    if not src_id or not dst_id or src_id == dst_id:
        return
    eid = alloc.allocate_from_locator("E", f"{rel}_{src_id}_{dst_id}")
    rec = (eid, src_id, rel, dst_id)
    if rec not in edges:
        _edge_budget_check(edges, max_edges)
        edges.append(rec)


def _resolve_sysml_name(
    name: str,
    nodes: list[dict[str, str]],
    name_index: dict[str, str],
    qname_index: dict[str, str],
    *,
    prefer: tuple[str, ...] = (),
) -> str | None:
    leaf = name.split("::")[-1].split(".")[-1]
    if prefer:
        for kind in prefer:
            for n in reversed(nodes):
                if n.get("name") == leaf and n.get("_kind") == kind:
                    return n.get("id")
    return qname_index.get(name) or name_index.get(leaf)


def _kind_of_node(nodes: list[dict[str, str]], nid: str) -> str:
    for n in nodes:
        if n.get("id") == nid:
            return n.get("_kind", "")
    return ""


def _emit_con_relations(
    pending_con: Sequence[tuple[str, str, str]],
    *,
    text: str,
    nodes: list[dict[str, str]],
    edges: list[tuple[str, str, str, str]],
    name_index: dict[str, str],
    qname_index: dict[str, str],
    alloc: IdAllocator,
    max_nodes: int,
    max_edges: int,
) -> None:
    """Cheap CON typedBy / hasPort / connects when names already projected."""
    for nid, type_name, body in pending_con:
        if type_name:
            dst = _resolve_sysml_name(
                type_name,
                nodes,
                name_index,
                qname_index,
                prefer=("CON", "PRT", "POR"),
            )
            if dst:
                _append_sysml_edge(
                    edges,
                    alloc,
                    nid,
                    "typedBy",
                    dst,
                    max_edges=max_edges,
                )
        if not body:
            continue
        for m in _END_TYPED.finditer(body):
            tname = m.group(1)
            dst = _resolve_sysml_name(
                tname,
                nodes,
                name_index,
                qname_index,
                prefer=("POR", "CON", "PRT"),
            )
            if not dst:
                continue
            rel = "hasPort" if _kind_of_node(nodes, dst) == "POR" else "typedBy"
            _append_sysml_edge(
                edges,
                alloc,
                nid,
                rel,
                dst,
                max_edges=max_edges,
            )
        for m in _END_CONNECT.finditer(body):
            dst = _resolve_sysml_name(
                m.group(1),
                nodes,
                name_index,
                qname_index,
                prefer=("POR", "PRT"),
            )
            if dst:
                _append_sysml_edge(
                    edges,
                    alloc,
                    nid,
                    "connects",
                    dst,
                    max_edges=max_edges,
                )
        for m in _CONNECT_STMT.finditer(body):
            for path in (m.group(1), m.group(2)):
                dst = _resolve_sysml_name(
                    path,
                    nodes,
                    name_index,
                    qname_index,
                    prefer=("POR", "PRT"),
                )
                if dst:
                    _append_sysml_edge(
                        edges,
                        alloc,
                        nid,
                        "connects",
                        dst,
                        max_edges=max_edges,
                    )
    for m in _CONNECT_STMT.finditer(text):
        src = _resolve_sysml_name(
            m.group(1),
            nodes,
            name_index,
            qname_index,
            prefer=("POR", "PRT"),
        )
        dst = _resolve_sysml_name(
            m.group(2),
            nodes,
            name_index,
            qname_index,
            prefer=("POR", "PRT"),
        )
        if src and dst:
            _append_sysml_edge(
                edges,
                alloc,
                src,
                "connects",
                dst,
                max_edges=max_edges,
            )


_KIND_PREFIXES = (
    "PKG",
    "PRT",
    "REQ",
    "POR",
    "CON",
)


def _match_props_for_node(n: dict[str, str]) -> str:
    """Locator properties for pattern MATCH (not a store key)."""
    prefer = (
        "qname",
        "requirementId",
        "path",
        "name",
    )
    props: dict[str, str] = {}
    for key in prefer:
        val = n.get(key, "")
        if val:
            props[key] = val
            if key in ("qname", "requirementId"):
                break
    if not props:
        props = {
            k: v
            for k, v in n.items()
            if k not in {"id", "_kind"} and v and not str(k).startswith("_")
        }
    return _emit_props(props)


def _nodes_edges_to_gql(
    nodes: Iterable[dict[str, str]],
    edges: Iterable[tuple[str, str, str, str]],
) -> list[str]:
    lines: list[str] = []
    by_id: dict[str, dict[str, str]] = {}
    for n in nodes:
        nid = n.get("id", "")
        kind = n.get("_kind", "")
        if not kind:
            kind = nid.split("_", 1)[0] if "_" in nid else "PRT"
            for prefix in _KIND_PREFIXES:
                if nid.startswith(prefix + "_"):
                    kind = prefix
                    break
        n = dict(n)
        n["_kind"] = kind
        if nid:
            by_id[nid] = n
        props = {
            k: v
            for k, v in n.items()
            if k not in {"id", "_kind"} and v and not str(k).startswith("_")
        }
        prop_s = _emit_props(props)
        lines.append(f"CREATE (:{kind} {prop_s})")

    for _eid, src, rel, dst in edges:
        a = by_id.get(src, {"id": src, "_kind": "PRT"})
        b = by_id.get(dst, {"id": dst, "_kind": "PRT"})
        ak = a.get("_kind") or "PRT"
        bk = b.get("_kind") or "PRT"
        lines.append(
            f"MATCH (a:{ak} {_match_props_for_node(a)}), "
            f"(b:{bk} {_match_props_for_node(b)})\n"
            f"CREATE (a)-[:{rel}]->(b)"
        )
    flat: list[str] = []
    for line in lines:
        if "\n" in line:
            parts = line.split("\n")
            flat.append("\n".join(parts))
        else:
            flat.append(line)
    return flat


def _edge_budget_check(
    edges: list[tuple[str, str, str, str]],
    max_edges: int,
) -> None:
    if len(edges) >= max_edges:
        raise MemNetError(
            "ingest_budget",
            f"edge budget exceeded (max_edges={max_edges})",
        )


def _budget_over(
    nodes: list[dict[str, str]],
    max_nodes: int,
    edges: list[tuple[str, str, str, str]],
    max_edges: int,
) -> None:
    """Post-project hard refuse. Equality is still in budget."""
    if len(nodes) > max_nodes:
        raise MemNetError(
            "ingest_budget",
            f"pin budget exceeded (max_nodes={max_nodes})",
        )
    if len(edges) > max_edges:
        raise MemNetError(
            "ingest_budget",
            f"edge budget exceeded (max_edges={max_edges})",
        )
