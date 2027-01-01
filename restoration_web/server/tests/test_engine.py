"""Checks for the Python engine (run with: pytest)."""
import networkx as nx
import pytest

import network33 as net
import python_engine as pe


def test_base_case_fbs():
    V, loss = net.fbs(net.closed_lines())
    assert loss == pytest.approx(202.68, abs=0.01)
    assert V.min() == pytest.approx(0.9131, abs=1e-4) and V.argmin() + 1 == 18


def test_fault_29_30_matches_matlab():
    r = pe.restore_fault(29, 30)
    assert r["dead_buses"] == [30, 31, 32, 33] and r["P_out"] == 620
    assert r["closed_ties"] == [(12, 22), (18, 33)]
    assert r["opened_lines"] == [(11, 12)]
    assert r["shed_buses"] == [30] and r["P_shed"] == pytest.approx(200)
    assert r["P_served"] == pytest.approx(3515)
    assert r["V_min"] == pytest.approx(0.9050, abs=1e-4) and r["V_min_bus"] == 30
    assert r["P_loss"] == pytest.approx(125.80, abs=0.01)
    assert r["P_loss_fault"] == pytest.approx(95.81, abs=0.01)


def test_fault_6_7_matches_table():
    r = pe.restore_fault(6, 7)
    assert r["closed_ties"] == [(12, 22)] and r["opened_lines"] == [] and r["P_shed"] == 0
    assert r["V_min"] == pytest.approx(0.926, abs=1e-3) and r["P_loss"] == pytest.approx(168.2, abs=0.1)


def test_fault_2_3_matches_table():
    r = pe.restore_fault(2, 3)
    assert r["closed_ties"] == [(8, 21), (12, 22), (18, 33)]
    assert r["opened_lines"] == [(8, 9), (31, 32)]
    assert r["P_served"] == pytest.approx(2585) and r["P_shed"] == pytest.approx(1130)
    assert r["V_min"] >= 0.90 and r["V_min_bus"] == 24


@pytest.mark.parametrize("f,t", [(f, t) for f, t, _, _ in net.LINES])
def test_every_fault_is_radial_and_within_limits(f, t):
    r = pe.restore_fault(f, t)
    closed = net.closed_lines((f, t), r["closed_ties"], r["opened_lines"])
    assert net.edge(f, t) not in closed
    live = net.energized(closed)
    g = nx.Graph(list(closed))
    assert nx.is_forest(g)                                   # no loops
    assert r["V_min"] >= 0.90 - 1e-6                          # voltage limit
    assert set(r["unserved_buses"]) == set(net.LOADS) - live
    assert r["P_served"] + r["P_shed"] + net.total_load_kw(r["unserved_buses"]) == pytest.approx(3715)


def test_fbs_rejects_a_loop():
    with pytest.raises(ValueError, match="not radial"):
        net.fbs(net.closed_lines() | {(12, 22)})


def test_fbs_shed_and_served_not_both():
    with pytest.raises(ValueError):
        net.fbs(net.closed_lines(), shed=[18], served={18: 1.0})


def test_no_engine_warnings_for_29_30():
    assert pe.restore_fault(29, 30)["warnings"] == []
