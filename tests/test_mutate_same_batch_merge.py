"""Same-batch MERGE sees earlier CREATEs; rename onto a duplicated nickname refuses.

MN-REQ-03.3: a MERGE after a CREATE of the same node in one batch must not make a
second node. A rename onto a nickname held by 2+ nodes refuses cue_conflict like SET.
Content here is synthetic.
"""

from __future__ import annotations

import pytest

from memnet.exceptions import MemNetError
from memnet.mutate_gate import MutateGate
from memnet.session import open_session

_MAP = ["SCHEMA PRT ; fields=id name role"]


def _apply(ss, lines):
    return MutateGate(ss).apply(list(lines), mode="mutate", allow_new_relation=True)


def _nodes(ss, **props):
    return ss.store.match_nodes(tag="PRT", props=props)


def test_create_then_merge_same_batch_one_node(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, ["CREATE (:PRT {id: 'b1', name: 'a'})", "MERGE (:PRT {id: 'b1'})"])
    assert len(_nodes(ss, id="b1")) == 1


def test_create_then_merge_with_props_one_node(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(
        ss,
        ["CREATE (:PRT {id: 'b2', name: 'a'})", "MERGE (:PRT {id: 'b2', name: 'a'})"],
    )
    assert len(_nodes(ss, id="b2")) == 1


def test_merge_then_merge_same_batch_one_node(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, ["MERGE (:PRT {id: 'b3'})", "MERGE (:PRT {id: 'b3'})"])
    assert len(_nodes(ss, id="b3")) == 1


def test_merge_other_nickname_still_creates(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, ["CREATE (:PRT {id: 'b4'})", "MERGE (:PRT {id: 'b5'})"])
    assert len(_nodes(ss, id="b4")) == 1
    assert len(_nodes(ss, id="b5")) == 1


def test_rename_onto_duplicated_nickname_refuses(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, ["CREATE (:PRT {id: 'd1'})", "CREATE (:PRT {id: 'd1'})", "CREATE (:PRT {id: 'x1'})"])
    assert len(_nodes(ss, id="d1")) == 2
    with pytest.raises(MemNetError) as exc:
        _apply(ss, ["MATCH (n:PRT {id: 'x1'}) SET n.id = 'd1'"])
    assert exc.value.code == "cue_conflict"
    assert len(_nodes(ss, id="d1")) == 2
    assert len(_nodes(ss, id="x1")) == 1


def test_rename_onto_single_holder_still_id_occupied(memnet_temp):
    ss = open_session(map_lines=list(_MAP))
    _apply(ss, ["CREATE (:PRT {id: 's1'})", "CREATE (:PRT {id: 'x2'})"])
    with pytest.raises(MemNetError) as exc:
        _apply(ss, ["MATCH (n:PRT {id: 'x2'}) SET n.id = 's1'"])
    assert exc.value.code == "id_occupied"
