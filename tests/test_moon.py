import pytest
import numpy as np
import numpy.testing as npt

from castor.moon import (
    krisciunas_schaefer_1991,
    calculate_sky_brightness,
    get_moon_and_target_geometry,
    ecliptic_latitude,
    calculate_zodiacal_brightness_nl,
    ZODIACAL_REFERENCE_ECLIPTIC_LATITUDE_DEG,
)

# ==========================================
# 1. Core physics engine tests (KS91 model)
# ==========================================

def test_ks91_vectorization():
    """Ensure the KS91 empirical model fully supports NumPy array operations"""
    alpha = np.array([0.0, 90.0, 180.0])
    rho = np.array([30.0, 60.0, 90.0])
    z_moon = np.array([30.0, 45.0, 60.0])
    z_target = np.array([30.0, 45.0, 60.0])
    
    result = krisciunas_schaefer_1991(alpha, rho, z_moon, z_target)
    
    assert isinstance(result, np.ndarray)
    assert len(result) == 3

def test_ks91_physical_limits():
    """Physical limits: ensure full moon vs. new moon, and near vs. far distance,
    brightness relationships match real physics"""
    base_args = {"z_moon_deg": 45.0, "z_target_deg": 45.0}
    
    b_full_moon = krisciunas_schaefer_1991(alpha_deg=0.0, rho_deg=60.0, **base_args)
    b_new_moon = krisciunas_schaefer_1991(alpha_deg=180.0, rho_deg=60.0, **base_args)
    assert b_full_moon > (b_new_moon * 10.0)
    
    b_close = krisciunas_schaefer_1991(alpha_deg=0.0, rho_deg=10.0, **base_args)
    b_far = krisciunas_schaefer_1991(alpha_deg=0.0, rho_deg=90.0, **base_args)
    assert b_close > b_far

# ==========================================
# 2. Sky brightness integration logic tests (moon rise/set edge cases)
# ==========================================

def test_sky_brightness_moon_below_horizon(monkeypatch):
    """Edge-case test: when the moon is below the horizon, total sky brightness must
    exactly equal the moonless dark-sky magnitude"""
    def mock_geometry(*args, **kwargs):
        return (0.0, 60.0, 95.0, 45.0)
    
    monkeypatch.setattr("castor.moon.get_moon_and_target_geometry", mock_geometry)
    
    base_dark_sky = 21.5
    result_mag = calculate_sky_brightness(
        target_ra=0.0, target_dec=0.0, 
        obs_time_utc="2026-01-01T00:00:00", 
        mu_dark=base_dark_sky,
        extinction_coeff=0.15,
    )
    
    assert result_mag == pytest.approx(base_dark_sky)

def test_sky_brightness_moon_above_horizon(monkeypatch):
    """Logic test: when the moon is above the horizon, total sky brightness must brighten"""
    def mock_geometry(*args, **kwargs):
        return (0.0, 30.0, 30.0, 30.0)
    
    monkeypatch.setattr("castor.moon.get_moon_and_target_geometry", mock_geometry)
    
    base_dark_sky = 21.5
    result_mag = calculate_sky_brightness(
        target_ra=0.0, target_dec=0.0, 
        obs_time_utc="2026-01-01T00:00:00", 
        mu_dark=base_dark_sky,
        extinction_coeff=0.15,
    )
    
    assert result_mag < base_dark_sky

# ==========================================
# 3. Ephemeris engine execution tests (Ephemeris Sanity Check & Vectorization)
# ==========================================

def test_ephemeris_execution_scalar():
    """Ensure Astropy ephemeris computation runs for a single point without type errors"""
    result = get_moon_and_target_geometry(
        target_ra=10.68, target_dec=41.27, 
        obs_time_utc="2026-07-23T12:00:00" 
    )
    
    assert len(result) == 4
    for val in result:
        # numpy.where and astropy may return a float, np.float64, or a 0-d array once unwrapped
        assert np.isscalar(val) or (isinstance(val, np.ndarray) and val.ndim == 0)

def test_ephemeris_time_series_vectorization():
    """Ensure the core ephemeris engine correctly handles a time array (List[str] -> NDArray)"""
    # Given three consecutive time points
    time_series = [
        "2026-07-23T12:00:00",
        "2026-07-23T13:00:00",
        "2026-07-23T14:00:00"
    ]
    
    # 1. Test that the geometry calculation outputs an array of length 3
    alpha, rho, z_moon, z_target = get_moon_and_target_geometry(
        target_ra=10.68, target_dec=41.27, obs_time_utc=time_series
    )
    assert isinstance(z_moon, np.ndarray)
    assert len(z_moon) == 3
    
    # 2. Test that the sky brightness calculation outputs an array of length 3
    mu_sky_array = calculate_sky_brightness(
        target_ra=10.68, target_dec=41.27,
        obs_time_utc=time_series,
        mu_dark=21.5,
        extinction_coeff=0.15,
    )
    assert isinstance(mu_sky_array, np.ndarray)
    assert len(mu_sky_array) == 3


# ==========================================
# 4. Zodiacal light (QUESTIONS.md 9/10)
# ==========================================

def test_ecliptic_latitude_is_a_pure_coordinate_transform():
    """No time, no site — the ecliptic does not move relative to the stars."""
    on_the_ecliptic = ecliptic_latitude(target_ra=0.0, target_dec=0.0)
    near_the_pole = ecliptic_latitude(target_ra=270.0, target_dec=66.56)

    assert on_the_ecliptic == pytest.approx(0.0, abs=0.01)
    assert near_the_pole == pytest.approx(90.0, abs=0.01)


def test_zodiacal_brightness_recombines_to_the_original_measurement():
    """At the reference latitude, mu_dark plus the zodiacal term must reproduce
    exactly what zodiacal_share was computed to remove — that recombination is
    the whole point of the split, and is what validation/test_lulin.py checks
    per band against real photometry. Here it is checked as pure algebra: 21.44
    split into a 21.79 local baseline and a 0.274 share must add back to 21.44.
    """
    mu_local = 21.79
    share = 0.274

    b_zodi = calculate_zodiacal_brightness_nl(
        ZODIACAL_REFERENCE_ECLIPTIC_LATITUDE_DEG, share, mu_local)
    b_local = 34.08 * (10.0 ** (0.4 * (22.5 - mu_local)))
    mu_total = 22.5 - 2.5 * np.log10((b_local + b_zodi) / 34.08)

    assert mu_total == pytest.approx(21.44, abs=0.005)


def test_zodiacal_brightness_fades_towards_the_poles():
    """Real zodiacal light is brightest near the ecliptic plane. `>=` at 60/90
    because the shape table is documented to saturate there, not keep falling."""
    share, mu_local = 0.274, 21.79
    b = {lat: calculate_zodiacal_brightness_nl(lat, share, mu_local)
         for lat in (0.0, 15.9, 30.0, 60.0, 90.0)}

    assert b[0.0] > b[15.9] > b[30.0] > b[60.0]
    assert b[60.0] >= b[90.0]


def test_zodiacal_share_none_matches_the_old_unsplit_behaviour():
    """A profile that carries no zodiacal_share (VLT, other, Lulin's u') must
    compute exactly as it did before this parameter existed — this is the
    backward-compatibility guarantee the whole feature depends on."""
    kwargs = dict(target_ra=270.0, target_dec=66.56,
                  obs_time_utc="2026-07-23T12:00:00",
                  mu_dark=21.5, extinction_coeff=0.17)

    without_the_parameter = calculate_sky_brightness(**kwargs)
    with_it_explicitly_absent = calculate_sky_brightness(**kwargs, zodiacal_share=None)

    assert with_it_explicitly_absent == pytest.approx(without_the_parameter)


def test_zodiacal_share_brightens_the_sky_relative_to_local_only():
    """Adding a real, positive flux component can only brighten the sky (smaller
    mag), never dim it — checked at a pointing away from the reference latitude
    so the zodiacal term is not exactly what mu_dark already had split out."""
    kwargs = dict(target_ra=270.0, target_dec=66.56,   # near the ecliptic pole
                  obs_time_utc="2026-07-23T12:00:00",
                  mu_dark=21.79, extinction_coeff=0.17)

    local_only = calculate_sky_brightness(**kwargs)
    with_zodiacal = calculate_sky_brightness(**kwargs, zodiacal_share=0.274)

    assert with_zodiacal < local_only


def test_moonlight_uses_the_v_extinction_and_its_measured_multiple():
    """QUESTIONS.md 21: KS91 scales with the V extinction it was fitted with, so a red
    band's own k must not shrink its moonlight, and moon_scale multiplies what is left.
    Defaults keep the old sky exactly."""
    from castor import moon as m
    geo = (30.0, 40.0, 40.0, 30.0)           # gibbous moon, 40 deg away, both well up
    args = dict(target_ra=10.0, target_dec=20.0, obs_time_utc="2026-11-20T15:00:00Z",
                mu_dark=21.0, extinction_coeff=0.07, geometry=geo)
    nl = lambda mu: 10 ** (0.4 * (22.5 - mu))
    XT = (1 - 0.96 * np.sin(np.radians(30.0)) ** 2) ** -0.5     # KS91 eq. 3
    XM = (1 - 0.96 * np.sin(np.radians(40.0)) ** 2) ** -0.5
    dark = nl(21.0)
    old = nl(m.calculate_sky_brightness(**args)) - dark
    with_v = nl(m.calculate_sky_brightness(**args, moon_extinction_coeff=0.17)) - dark
    scaled = nl(m.calculate_sky_brightness(**args, moon_extinction_coeff=0.17, moon_scale=2.0)) - dark
    assert m.calculate_sky_brightness(**args, moon_scale=1.0, moon_extinction_coeff=None) == m.calculate_sky_brightness(**args)
    assert with_v / old == pytest.approx(
        (1 - 10 ** (-0.4 * 0.17 * XT)) / (1 - 10 ** (-0.4 * 0.07 * XT))
        * 10 ** (-0.4 * (0.17 - 0.07) * XM), rel=1e-6)
    assert scaled / with_v == pytest.approx(2.0, rel=1e-9)


def test_ks91_is_the_published_formula():
    """KS91 eqs. 15, 20, 21 as printed, Rayleigh constant included: far from the moon
    the sky stays lit (QUESTIONS.md 21). Full moon, both at Z = 30 deg, k = 0.172."""
    from castor.moon import krisciunas_schaefer_1991 as ks
    def published(rho):
        X = (1 - 0.96 * np.sin(np.radians(30.0)) ** 2) ** -0.5
        f = 10 ** 5.36 * (1.06 + np.cos(np.radians(rho)) ** 2) + 10 ** (6.15 - rho / 40)
        return f * 10 ** (-0.4 * (-12.73 + 16.57)) * 10 ** (-0.4 * 0.172 * X) * (1 - 10 ** (-0.4 * 0.172 * X))
    for rho in (15.0, 45.0, 90.0, 120.0, 170.0):
        assert ks(0.0, rho, 30.0, 30.0, k_ext_v=0.172) == pytest.approx(published(rho), rel=1e-9)
    # Rayleigh floor: 90 and 120 deg from a full moon differ by under 30%, not by 4x.
    assert ks(0.0, 120.0, 30.0, 30.0) / ks(0.0, 90.0, 30.0, 30.0) > 0.7
    assert ks(0.0, 5.0, 30.0, 30.0) == pytest.approx(
        (10 ** 5.36 * (1.06 + np.cos(np.radians(5.0)) ** 2) + 6.2e7 * 5.0 ** -2)
        / (10 ** 5.36 * (1.06 + np.cos(np.radians(15.0)) ** 2) + 10 ** (6.15 - 15.0 / 40))
        * ks(0.0, 15.0, 30.0, 30.0), rel=1e-9)


def test_transparency_dims_the_target_not_the_sky():
    """A typical night's thin cloud (environment.transparency) scales the source, peak and S/N, not the sky."""
    from castor import schema
    from castor.calculator import run_calculation
    from castorCLI import presets
    from castorCLI.main import ASSUMPTIONS

    def run(t):
        d = presets.load().resolve("lulin", "SLT", optic_filter="Sloan_r")
        d["target"] = {"ra": 10.0, "dec": 20.0, "morphology": {"type": "point"}, "sed": {"type": "flat"},
                       "brightness": {"type": "ab_mag", "target_mag": 19.0}}
        d["environment"].update(total_fwhm=2.3, observing_time_utc="2026-11-20T15:00:00Z", auto_calc_background=False,
                                transparency=t)
        d["options"] = {"type": "solve_snr", "single_exp_time": 300.0, "num_exposures": 1}
        for path, value, _ in ASSUMPTIONS:
            node = d
            *parts, last = path.split(".")
            for p in parts:
                node = node.setdefault(p, {})
            node.setdefault(last, value)
        return run_calculation(schema.ObservationRequest.model_validate(d))

    clear, typical = run(1.0), run(0.91)
    assert typical.budget.source_count_rate == pytest.approx(0.91 * clear.budget.source_count_rate, rel=1e-9)
    assert typical.budget.sky_count_rate == clear.budget.sky_count_rate
    assert typical.core.total_snr < clear.core.total_snr


def test_van_rhijn_off_is_the_flat_sky_it_was():
    """None or 0 changes nothing: every site without the measurement keeps a flat sky."""
    from castor import moon as m
    assert m.van_rhijn_factor(60.0, 0.07, None) == 1.0
    assert m.van_rhijn_factor(60.0, 0.07, 0.0) == 1.0
    npt.assert_allclose(m.van_rhijn_factor(np.array([0.0, 60.0]), 0.07, None), [1.0, 1.0])
    assert m.apply_zodiacal_baseline(21.0, 10.0, 20.0, None) == 21.0


def test_van_rhijn_is_ks91_eq2_as_published():
    """B(Z) = B_zen 10^(-0.4 k (X-1)) X with X = (1 - 0.96 sin^2 Z)^-1/2 (KS91 eq. 2)."""
    from castor import moon as m
    X = 1.0 / np.sqrt(1.0 - 0.96 * np.sin(np.radians(60.0)) ** 2)
    assert m.van_rhijn_factor(0.0, 0.07, 1.0) == pytest.approx(1.0)
    assert m.van_rhijn_factor(60.0, 0.07, 1.0) == pytest.approx(X * 10 ** (-0.4 * 0.07 * (X - 1)))
    # About 0.63 mag brighter at Z = 60 in r', the size Lulin's moonless frames show (QUESTIONS.md 23).
    assert 2.5 * np.log10(m.van_rhijn_factor(60.0, 0.07, 1.0)) == pytest.approx(0.63, abs=0.02)
    # Finite at the horizon, and a strongly extinguished band (u') brightens less.
    assert np.isfinite(m.van_rhijn_factor(90.0, 0.07, 1.0))
    assert m.van_rhijn_factor(60.0, 0.44, 1.0) < m.van_rhijn_factor(60.0, 0.07, 1.0)
    # A share blends linearly with the flat sky.
    assert m.van_rhijn_factor(60.0, 0.07, 0.5) == pytest.approx(1 + 0.5 * (m.van_rhijn_factor(60.0, 0.07, 1.0) - 1))


def test_van_rhijn_brightens_only_the_local_part():
    """The zodiacal part keeps its own pointing dependence; only airglow and light pollution
    lengthen with the column."""
    from castor import moon as m
    factor = 1.5
    local = 34.08 * 10 ** (0.4 * (22.5 - 21.26))
    whole = 34.08 * 10 ** (0.4 * (22.5 - m.apply_zodiacal_baseline(21.26, 30.0, 16.0, 0.267)))
    zodi = whole - local
    shaped = 34.08 * 10 ** (0.4 * (22.5 - m.apply_zodiacal_baseline(21.26, 30.0, 16.0, 0.267, factor)))
    assert shaped == pytest.approx(local * factor + zodi)
