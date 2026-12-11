"""Built-in EDG + LAW + PROXY field definitions."""

from __future__ import annotations

from memnet.models import TagDef, TagMap

EDG_FIELDS = ["id", "src", "relation", "dist", "at", "attrs", "recycle"]
# Edge keys the engine itself writes on a relationship: the bind ports
# (fromPort / toPort on the wire) and carries / wire. They are not EDG columns.
# A snapshot's SCHEMA EDG line names the ones some row holds, after EDG_FIELDS,
# so a snapshot with none of them stays byte-identical to 0.21.2.
EDG_OPTIONAL_FIELDS = frozenset({"src_port", "dist_port", "carries", "wire"})
LAW_FIELDS = ["id", "name", "cycle", "mechanism", "constraint"]
# One-hop pointer to a node in a session (memnet.proxy). Not a reserved tag: it is written.
PROXY_FIELDS = ["id", "target_session", "target", "target_backend"]

FIXED_TAGS: dict[str, TagDef] = {
    "EDG": TagDef(tag="EDG", fields=EDG_FIELDS, kind="edge"),
    "LAW": TagDef(tag="LAW", fields=LAW_FIELDS, kind="node"),
    "PROXY": TagDef(tag="PROXY", fields=PROXY_FIELDS, kind="node"),
}

# Fixed tags whose SCHEMA line a snapshot does not carry (the loader merges every
# fixed tag back in). A snapshot with no PROXY row stays byte-identical to 0.20.8,
# and a build without the PROXY tag refuses a PROXY row unknown_tag.
SNAPSHOT_OMIT_SCHEMA = frozenset({"PROXY"})


_FIXED_OPTIONAL: dict[str, frozenset[str]] = {"EDG": EDG_OPTIONAL_FIELDS}


def fixed_extra_refused(tag: str, key: str) -> bool:
    """True when ``key`` on a row of fixed ``tag`` cannot persist (save refuses it).

    A fixed tag's SCHEMA is engine-defined, so a snapshot widens it only by the
    tag's optional keys (EDG: ``EDG_OPTIONAL_FIELDS``). Any other key fails closed.
    """
    return key not in _FIXED_OPTIONAL.get(tag, frozenset())


def capped_field_count(tag: str, fields: list[str]) -> int:
    """Width the ``max_fields`` cap counts. A fixed tag's optional keys are engine
    columns, not fields the caller declared, so they do not count."""
    optional = _FIXED_OPTIONAL.get(tag)
    if not optional:
        return len(fields)
    return sum(1 for f in fields if f not in optional)


def fixed_tag_map() -> TagMap:
    return TagMap(tags=dict(FIXED_TAGS))
