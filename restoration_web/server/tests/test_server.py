"""Checks for the server: the website must receive exactly the numbers of the engine and of MATLAB."""
import pytest
from fastapi.testclient import TestClient

import main
import network33 as net
import python_engine as eng
import results_io

web = TestClient(main.app)


@pytest.mark.slow
@pytest.mark.parametrize("f,t", main.NORMAL_LINES)
def test_server_sends_the_engine_result(f, t):
    """Run the engine again and compare with what the website receives (all 32 faults)."""
    new = eng.restore_fault(f, t)
    got = web.get(f"/api/fault/{f}/{t}").json()
    assert got["closed_ties"] == main.ids(new["closed_ties"])
    assert got["opened_lines"] == main.ids(new["opened_lines"])
    assert got["shed_buses"] == new["shed_buses"]
    assert got["P_served"] == pytest.approx(new["P_served"])
    assert got["P_loss"] == pytest.approx(new["P_loss"], abs=1e-6)
    assert got["views"]["restored"]["V"] == pytest.approx(list(new["V_rest"]), abs=1e-9)
    o = got["outcome"]
    assert o["never_lost"] + o["restored"] + o["shed"] + o["cut_off"] == pytest.approx(net.total_load_kw())


def test_all_faults_are_the_same_as_matlab():
    data = web.get("/api/matlab").json()
    assert len(data["rows"]) == 32 and data["problems"] == []
    assert all(r["same"] for r in data["rows"])


def test_fault_29_30_drawing():
    d = web.get("/api/fault/30/29").json()               # the order of the two buses does not matter
    assert [s["text"] for s in d["sequence"]] == [
        "Open line 29-30", "Open line 11-12", "Shed bus 30 load", "Close tie 12-22", "Close tie 18-33"]
    lines = d["views"]["restored"]["lines"]
    assert lines["29-30"] == "fault" and lines["11-12"] == "opened" and lines["18-33"] == "tie_closed"
    assert d["views"]["restored"]["buses"]["30"] == "shed"


def test_partial_shedding_never_serves_less():
    for f, t in main.NORMAL_LINES:
        whole, part = (web.get(f"/api/fault/{f}/{t}?partial={p}").json() for p in ("false", "true"))
        assert part["partial"] and part["P_served"] >= whole["P_served"] - 0.5, (f, t)
        assert part["V_min"] >= 0.9 - 1e-6, (f, t)


def test_bad_input():
    assert web.get("/api/fault/1/33").status_code == 404
    assert web.post("/api/matlab/upload?name=x.mat", content=b"not a mat file").status_code == 400
    assert web.post("/api/matlab/upload?name=x.mat", content=b"0" * 1_100_000).status_code == 413


def test_upload_matlab_file():
    path = main.HERE / "results" / "matlab" / "results_29_30.mat"
    got = web.post("/api/matlab/upload?name=results_29_30.mat", content=path.read_bytes()).json()
    assert got["id"] == "29-30" and got["same"]


def test_saved_results_belong_to_this_engine():
    assert not main.saved_results_are_old()
    for folder in (main.SAVED, main.SAVED_PARTIAL):
        assert (folder / "engine_hash.txt").exists()
        assert len(results_io.list_result_files(folder)) == 32
