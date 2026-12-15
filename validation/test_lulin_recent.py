"""The refit script's time window (validation/lulin_recent.py, QUESTIONS.md 23)."""
import json

import lulin_recent as lr


def frame(cam, day):
    return {"cam": cam, "date": f"{day}T14:00:00"}


def test_months_count_back_from_a_day():
    assert lr._months_before("2026-12-14", 6) == "2026-06-14"
    assert lr._months_before("2026-03-31", 6) == "2025-09-28"


def test_since_and_until_bound_the_nights():
    frames = [frame("A", d) for d in ("2026-01-01", "2026-06-01", "2026-12-01")]
    kept = lr._window(frames, "2026-02-01", "2026-12-01", None)
    assert [f["date"][:10] for f in kept] == ["2026-06-01"]


def test_months_are_each_cameras_own():
    """A camera off the telescope for months keeps its own last months of sky: SLT's
    cameras take turns, and a window counted from the newest frame of all would leave the
    one that was away with nothing."""
    frames = [frame("DZ936", d) for d in ("2026-01-10", "2026-04-20", "2026-05-20")] + \
             [frame("DU934P", d) for d in ("2026-05-01", "2026-10-01", "2026-12-10")]
    kept = {(f["cam"], f["date"][:10]) for f in lr._window(frames, None, None, 3)}
    assert kept == {("DZ936", "2026-04-20"), ("DZ936", "2026-05-20"), ("DU934P", "2026-10-01"),
                    ("DU934P", "2026-12-10")}


# ---- gains (QUESTIONS.md 24) ------------------------------------------------

def test_a_frame_in_adu_converts_with_its_gain():
    assert lr.electrons_per_unit({"cam": "SLT_DU934P", "gain": 1.088, "bunit": "adu"}) == 1.088
    assert lr.electrons_per_unit({"cam": "Sophia", "gain": 0.92, "bunit": "electron"}) == 1.0


def test_a_dz936_frame_named_with_the_du934ps_gain_holds_0_95():
    """The DZ936's frames from 2025-12 to 2026-11-06 carry the DU934P's 1.088: in ADU they are
    0.95 e-/ADU, and the ones stored as electrons hold 0.95/1.088 of what they say."""
    assert lr.electrons_per_unit({"cam": "SLT_DZ936", "gain": 1.088, "bunit": "adu"}) == 0.95
    assert lr.electrons_per_unit({"cam": "SLT_DZ936", "gain": 1.088, "bunit": "electron"}) == 0.95 / 1.088
    assert lr.electrons_per_unit({"cam": "SLT_DZ936", "gain": 0.95, "bunit": "adu"}) == 0.95


def test_frames_named_gain_2_are_left_out(tmp_path):
    good = {"file": "a", "target": "T", "band": "r", "tel": "SLT", "cam": "SLT_DU934P", "gain": 1.088,
            "exptime": 300.0, "date": "2024-04-20T14:00:00", "ra": 10.0, "dec": 5.0, "bunit": "adu",
            "sky": 100.0, "pix_std": 10.0}
    path = tmp_path / "sky.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in (good, {**good, "file": "b", "gain": 2.0})) + "\n{cut sh")
    assert [r["file"] for r in lr._frames(str(path))] == ["a"]


# ---- zero points and throughput ---------------------------------------------

def test_a_night_is_the_evening_it_starts():
    assert lr._night("2026-11-10T11:30:00") == "2026-11-10"     # 19:30 local
    assert lr._night("2026-11-10T20:30:00") == "2026-11-10"     # 04:30 local, next morning
    assert lr._night("2026-11-10T03:00:00") == "2026-11-09"     # 11:00 local belongs to the night before


def test_catalogue_cells_are_shared_by_nearby_pointings():
    assert lr.catalog_cell(10.00, 20.01) == lr.catalog_cell(10.05, 19.95)
    assert lr.catalog_cell(10.0, 20.0) != lr.catalog_cell(10.0, 20.3)


def _bare_doc():
    """The shipped file without its camera-keyed throughputs, so a fit starts from one per telescope."""
    doc = json.loads(lr.PRESETS.read_text())
    cameras = doc["profiles"]["lulin"]["cameras"]
    for entry in doc["profiles"]["lulin"]["filters"].values():
        for key in [k for k in (entry.get("telescope") or {}) if k in cameras]:
            del entry["telescope"][key]
    return doc


def _zp_frames(tmp_path, offsets):
    """zp output whose zero points sit `offsets[(cam, band)]` mag above CASTOR's typical night."""
    from castorCLI import presets
    catalogue = presets.PresetFile.model_validate(_bare_doc())
    lines = []
    for (cam, band), off in offsets.items():
        tel = "LOT" if cam == "Sophia" else "SLT"
        for day in range(1, 8):
            rec = {"file": f"{cam}{band}{day}", "band": band, "tel": tel, "cam": cam,
                   "gain": 0.95 if cam == "SLT_DZ936" else 1.088, "bunit": "adu", "airmass": 1.3,
                   "date": f"2026-11-{day:02d}T14:00:00", "n": 30, "zp_std": 0.03}
            rec["zp"] = lr.predicted_zp(catalogue, rec) + off
            lines.append(json.dumps(rec))
    path = tmp_path / "zp.jsonl"
    path.write_text("\n".join(lines))
    return path


def _fit_args(tmp_path, zp, **kw):
    import argparse
    doc = tmp_path / "presets.json"
    doc.write_text(json.dumps(_bare_doc()))
    return argparse.Namespace(zp=str(zp), presets=str(doc), since=None, until=None, zp_months=12,
                              min_zp_nights=5, zp_tolerance=0.05, **kw), doc


def test_a_camera_gets_its_own_throughput_only_where_it_differs(tmp_path):
    """DZ936 (the newest SLT camera) sets SLT's i'; DU934P, 0.2 mag stronger, gets its own key;
    in r' the two agree within the tolerance and DU934P keeps none."""
    zp = _zp_frames(tmp_path, {("SLT_DZ936", "i"): -0.10, ("SLT_DU934P", "i"): 0.10,
                               ("SLT_DZ936", "r"): 0.0, ("SLT_DU934P", "r"): 0.02})
    args, path = _fit_args(tmp_path, zp)
    doc = json.loads(path.read_text())
    before_i = doc["profiles"]["lulin"]["filters"]["Sloan_i"]["telescope"]["SLT"]["optical_throughput"]
    before_r = doc["profiles"]["lulin"]["filters"]["Sloan_r"]["telescope"]["SLT"]["optical_throughput"]
    changes = []
    lr._fit_throughput(args, doc, changes)
    filters = doc["profiles"]["lulin"]["filters"]
    assert filters["Sloan_i"]["telescope"]["SLT"]["optical_throughput"] == round(before_i * 10 ** (0.4 * -0.10), 3)
    assert "SLT_DU934P" in filters["Sloan_i"]["telescope"]
    assert filters["Sloan_r"]["telescope"]["SLT"]["optical_throughput"] == before_r
    assert "SLT_DU934P" not in filters["Sloan_r"]["telescope"]
