"""The `lulin` profile's SLT half, against the night behind it.

Companion to test_lulin.py, which does the same job for LOT. Where these
disagree with presets.json, presets.json is what is wrong — every number
asserted here came out of real frames, and `slt.py` records how.

Note what is asserted about extinction: that *this night's* k is absent from
presets.json. The night produced a k per band and the k is not trustworthy;
slt.py's WHY_NO_EXTINCTION has the evidence. These tests pin both halves of
that — the ordering, which survives, and the absence of the values, which must.
The per-band k presets.json does carry came from a later night that rose and
set through the meridian (slt_dz936.py), and test_slt_dz936.py pins those.
"""
import math
import pytest

import slt
import slt_2026
from castor import physics
from castorCLI import presets

PROFILE = "lulin"
BANDS = ["u", "g", "r", "i", "z"]
#: bands presets.json now takes from Kinder's 2026 photometry (slt_2026.py, QUESTIONS.md 19); the rest are 2024-04-14
BANDS_2026 = ["g", "r", "i", "z"]
BANDS_2024 = [b for b in BANDS if b not in BANDS_2026]


@pytest.fixture(scope="module")
def shipped():
    return presets.load()


def _resolved(shipped, band):
    """What a caller naming SLT and this filter actually receives."""
    return shipped.resolve(PROFILE, telescope="SLT", camera="SLT_DU934P",
                           optic_filter=slt.FILTER_OF[band])


# ==========================================
# The reduction is self-consistent
# ==========================================

@pytest.mark.parametrize("band", BANDS)
def test_the_fit_kept_most_of_the_night(band):
    """Guards the reduction, not the engine. A clip that threw away most of a
    night would mean the fit, not the weather, was the problem."""
    m = slt.MEASURED[band]
    assert m["n_kept"] >= 0.7 * m["n_total"]
    assert m["n_kept"] >= 30


@pytest.mark.parametrize("band", BANDS)
def test_every_band_has_a_believable_throughput(band):
    m = slt.MEASURED[band]
    assert 0.0 < m["throughput"] < 1.0
    assert m["optical"] >= m["throughput"]      # dividing out QE and filter can only raise it


def test_extinction_falls_towards_the_red():
    """The one thing about extinction this night does establish.

    Rayleigh scattering goes as lambda^-4, so extinction must fall monotonically
    from u' to z'. The LOT 18-night fit puts r' highest instead — still a strict
    xfail in test_lulin.py. This dataset gets the ordering right, and gets it
    right on every cut of the data (whole night, ascending branch alone), which
    is why the ordering survives the transparency problem that sank the values.
    """
    k = [slt.MEASURED[b]["k"] for b in BANDS]
    assert k == sorted(k, reverse=True)


def test_the_extinction_ordering_is_not_within_the_errors():
    """Monotonic ordering means little if every band overlaps every other.

    Checks the span rather than adjacent pairs: u' and z' are separated by many
    times their combined uncertainty, so the trend is real even though the
    neighbouring bands are not each individually resolved.
    """
    u, z = slt.MEASURED["u"], slt.MEASURED["z"]
    separation = u["k"] - z["k"]
    combined_error = (u["k_err"] ** 2 + z["k_err"] ** 2) ** 0.5
    assert separation > 4 * combined_error


# ==========================================
# presets.json carries what was measured
# ==========================================

@pytest.mark.parametrize("band", BANDS)
def test_this_nights_extinction_did_not_reach_presets_json(shipped, band):
    """The one number this night could not deliver, asserted as absent.

    The fit produces a k per band and it is not usable: the sky faded 0.1-0.4
    mag between the two halves of the night at matched airmass, and because the
    target was setting, that fade is degenerate with the airmass term. See
    slt.WHY_NO_EXTINCTION. This test exists so that reinstating those values
    silently is not possible.

    Every band does now carry a k of its own, but from 2026-11-10, a night whose
    field rose and set through the meridian so the two branches could be
    compared (slt_dz936.py). The tolerance is the one this night's own fit
    error allows; none of the five lands inside it.
    """
    environment = _resolved(shipped, band)["environment"]
    measured = slt.MEASURED[band]
    assert abs(environment["extinction_coeff"] - measured["k"]) > measured["k_err"]


def test_the_fade_is_what_disqualified_the_extinction():
    """The evidence, kept as an assertion so the reasoning cannot rot.

    Bands that faded more between the halves of the night come out with more
    excess extinction over literature. That correlation is why the excess reads
    as weather rather than as a genuinely dusty site.
    """
    w = slt.WHY_NO_EXTINCTION
    fade = w["fade_at_matched_airmass_mag"]
    excess = {b: w["ascending_branch_only_k"][b] - w["literature_good_site_k"][b]
              for b in BANDS}
    # g' faded the most and is the most inflated; z' faded least among gri and is not inflated
    assert fade["g"] == max(fade.values())
    assert excess["g"] == max(excess.values())
    assert excess["z"] < 0.05


#: Bands whose 2024 throughput a later measurement has since corrected, by what factor.
#: u': 1.9 (0.7 mag), from SLT + DZ936 zero points on Gaia XP u stars, the transients'
#: zero points and the stars' S/N, and the sky on both cameras agreeing only once the
#: factor sits in the optical train rather than a QE — validation/QUESTIONS.md 21.
LATER = {"u": 0.39 / 0.205}


@pytest.mark.parametrize("band", BANDS_2024)
def test_preset_throughput_reproduces_the_measured_total(shipped, band):
    """The loop closes: what the file stores, multiplied back out by the engine's
    own chain, has to return the T_sys the photometry measured.

    This is the test that would have caught storing a raw T_sys where an implied
    optical train belongs, which is a factor of QE — about 20% — and exactly the
    shape of the FORS2 mistake this suite spent the month unpicking.
    """
    instrument = _resolved(shipped, band)["instrument"]
    reassembled = (instrument["telescope"]["optical_throughput"]
                   * instrument["camera"]["quantum_efficiency"]
                   * instrument["optic_filter"]["filter_transmission"])
    assert reassembled == pytest.approx(slt.MEASURED[band]["throughput"] * LATER.get(band, 1.0), rel=0.02)


@pytest.mark.parametrize("band", BANDS_2024)
def test_the_file_stores_the_optical_train_not_the_total(shipped, band):
    """And states which of the two conventions the number is in."""
    instrument = _resolved(shipped, band)["instrument"]
    expected = slt.implied_optical_throughput(
        band,
        instrument["camera"]["quantum_efficiency"],
        instrument["optic_filter"]["filter_transmission"],
    )
    assert instrument["telescope"]["optical_throughput"] == pytest.approx(expected * LATER.get(band, 1.0), rel=0.01)


def test_the_telescope_fallback_is_the_geometric_mean_of_its_bands(shipped):
    """A band with no measurement of its own falls back to the telescope's number,
    so that number has to represent the set rather than any one member."""
    optical = [slt_2026.preset_value(b) if b in BANDS_2026 else
               slt.implied_optical_throughput(b, _resolved(shipped, b)["instrument"]["camera"]["quantum_efficiency"],
                                              _resolved(shipped, b)["instrument"]["optic_filter"]["filter_transmission"])
               for b in BANDS]
    geometric_mean = 1.0
    for value in optical:
        geometric_mean *= value
    geometric_mean **= 1.0 / len(optical)

    stored = shipped.profile(PROFILE).telescopes["SLT"].telescope.optical_throughput
    assert stored == pytest.approx(geometric_mean, abs=0.002)


# ==========================================
# SLT against LOT
# ==========================================

def test_slt_is_not_more_efficient_than_lot(shipped):
    """The guess this replaced said it was, and there was never a reason to think so.

    presets.json used to give SLT 0.804 against LOT's measured 0.27-0.48 — a
    40 cm beating a metre by nearly two to one, unsourced. QUESTIONS.md 5 flagged
    it as implausible before there was any photometry to check it with; there now
    is, and it was implausible.
    """
    slt_optical = shipped.profile(PROFILE).telescopes["SLT"].telescope.optical_throughput
    lot_optical = shipped.profile(PROFILE).telescopes["LOT"].telescope.optical_throughput
    assert slt_optical < lot_optical
    assert slt_optical < 0.804 / 2      # the old guess was more than twice too high


def test_the_night_actually_swept_airmass():
    """Necessary for measuring extinction, and — as this night showed — not
    sufficient: the sweep was real and the transparency still ruined it."""
    low, high = slt.NIGHT["airmass"]
    assert high - low > 1.5


# ==========================================
# Four nights did not rescue the extinction
# ==========================================

def test_four_night_join_leaves_k_unidentified():
    """The joint fit's own covariance disqualifies it.

    Sharing one extinction across four nights and letting transparency float per
    night should have separated the airmass slope from the weather. It does not:
    k stays correlated with the per-night nuisance terms at 0.9+ (0.98 once a
    drift term is added), because the target sets every night and airmass tracks
    time. slt.MULTINIGHT records it; this pins that it cannot be quietly
    presented as a measurement. See analyze_slt_extinction.py.
    """
    assert slt.MULTINIGHT["model_A_corr_k_max"] >= 0.9
    assert slt.MULTINIGHT["model_B_corr_k_max"] >= 0.95


def test_four_nights_return_unphysical_extinction():
    """Real extinction is positive and smooth in wavelength. The joint fit
    returns negative k in several bands (stars brightening as they set), which
    is transparency, not air — the tell that the values are not usable."""
    assert min(slt.MULTINIGHT["model_A_k"].values()) < 0
    assert min(slt.MULTINIGHT["model_C_k"].values()) < 0


def test_the_committed_zero_points_reproduce_the_degeneracy():
    """The evidence is committed, not just quoted: re-fit the per-frame zero
    points and the identifiability tell has to come back the same.

    This is what makes the four-night result reproducible without the 4.6 GB of
    frames — the CSV and analyze_slt_extinction.py stand in for them.
    """
    pytest.importorskip("pandas", reason="analyze_slt_extinction needs pandas; "
                        "run this leg with `uv run --with numpy --with pandas`")
    import analyze_slt_extinction as ext

    df = ext._load()
    for band in BANDS:
        result = ext.fit_band(df, band, drift=True)
        assert result is not None
        assert result["corr_k"] >= 0.9      # k not identified, every band


# ==========================================
# 2026: Kinder's own photometry (slt_2026.py)
# ==========================================

@pytest.mark.parametrize("band", BANDS_2026)
def test_griz_agree_with_the_2026_measurement(shipped, band):
    """slt_2026.py's one or two nights per camera were the presets until QUESTIONS.md 24 measured
    each camera over a year of nights. Each camera's value now agrees with its own 2026 night within
    0.2 mag, which the cameras' mean they used to share did not (DU934P i' was 0.19 mag low)."""
    for camera in ("SLT_DU934P", "SLT_DZ936"):
        resolved = shipped.resolve(PROFILE, telescope="SLT", camera=camera, optic_filter=slt.FILTER_OF[band])
        ratio = resolved["instrument"]["telescope"]["optical_throughput"] / slt_2026.SLT_OPTICS_2026[band][camera]
        assert abs(2.5 * math.log10(ratio)) < 0.2


def test_the_cameras_agree_in_g_once_each_has_its_own_qe():
    """g' is where both cameras have plenty of frames: through each camera's band QE they give one telescope."""
    both = slt_2026.SLT_OPTICS_2026["g"]
    assert abs(both["SLT_DU934P"] - both["SLT_DZ936"]) / both["SLT_DZ936"] < 0.02


@pytest.mark.parametrize("band", ["i", "z"])
def test_band_qe_explains_most_of_the_red_gap_between_cameras(band):
    """Flat QE left the DU934P 1.6x (i') and 2.3x (z') above the DZ936; band QE brings both to 1.4-1.5x."""
    t, o = slt_2026.SLT_TSYS_2026[band], slt_2026.SLT_OPTICS_2026[band]
    assert o["SLT_DU934P"] / o["SLT_DZ936"] < t["SLT_DU934P"] / t["SLT_DZ936"]


@pytest.mark.parametrize("band", BANDS_2026)
def test_the_same_camera_measures_well_above_2024(band):
    """DU934P against DU934P: 2026 T_sys is 1.3-1.7x the 2024-04-14 night (SkyMapper, no colour term, ~15% drift)."""
    assert slt_2026.SLT_TSYS_2026[band]["SLT_DU934P"] / slt.MEASURED[band]["throughput"] > 1.25


@pytest.mark.parametrize("band", ["g", "r", "i"])
def test_the_same_method_reproduces_lot(shipped, band):
    """The check on the method: on LOT, whose presets came from 14 photometric nights, it lands within 10%."""
    stored = shipped.resolve(PROFILE, telescope="LOT", camera="Sophia",
                             optic_filter=slt.FILTER_OF[band])["instrument"]["telescope"]["optical_throughput"]
    assert slt_2026.LOT_2026[band]["median"] == pytest.approx(stored, rel=0.10)
