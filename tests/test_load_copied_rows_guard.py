"""MemStore.load_copied_rows indexes in bulk, so it refuses a store that is not empty."""

from __future__ import annotations

import pytest

from memnet.config import Caps
from memnet.exceptions import MemNetError
from memnet.mem_store import MemStore
from memnet.models import Record
from memnet.tag_map import load_map_from_lines


def _store() -> MemStore:
    return MemStore(load_map_from_lines(["@PRT: id|name|recycle"]), Caps())


def _prt(nick: str) -> Record:
    return Record(tag="PRT", fields={"id": nick, "name": "n", "recycle": "persistent"})


def _edge() -> Record:
    return Record(
        tag="EDG",
        fields={"id": "E1", "src": "A", "relation": "links", "dist": "B", "recycle": "x"},
    )


def _populated() -> MemStore:
    store = _store()
    store.upsert(_prt("A"))
    store.upsert(_prt("B"))
    store.upsert(_edge(), allow_new_relation=True)
    return store


def _state(store: MemStore):
    t = store._by_hid
    return (
        list(t),
        list(store.write_order),
        {k: set(v) for k, v in store._by_tag.items()},
        {k: dict(v) for k, v in t._tag_keys.items()},
        dict(t._hw),
        t._next_seq,
        store.change_count,
    )


def test_refuses_populated_store_and_leaves_it_unchanged():
    store = _populated()
    before = _state(store)
    with pytest.raises(MemNetError) as err:
        store.load_copied_rows([_prt("Q")], {"Q": 9})
    assert err.value.code == "store_not_empty"
    assert _state(store) == before


def test_refuses_edge_only_leftover_index():
    store = _populated()
    before = _state(store)
    with pytest.raises(MemNetError):
        store.load_copied_rows([], {})
    assert _state(store) == before


def test_store_emptied_by_deletes_counts_as_empty():
    store = _populated()
    for rec in list(store.list_records()):
        store.delete(rec.hid)
    store.load_copied_rows([_prt("Q")], {"Q": 9})
    assert [r.fields["id"] for r in store.list_records()] == ["Q"]
    assert store.id_high_water()["Q"] == 9


def test_copy_into_empty_store_matches_per_row_upsert():
    src = _populated()
    rows = [Record.model_construct(tag=r.tag, fields=r.fields, hid=r.hid) for r in src._by_hid.values()]
    dst = _store()
    dst.load_copied_rows(rows, src.id_high_water())
    assert [r.hid for r in dst.list_records()] == [r.hid for r in src.list_records()]
    assert dst.id_high_water() == src.id_high_water()
    assert dst.change_count == src.change_count
