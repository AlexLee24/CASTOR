"""The refit script's time window (validation/lulin_recent.py, QUESTIONS.md 23)."""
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
