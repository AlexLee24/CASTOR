import math
import numpy as np
from numpy.typing import NDArray
from typing import NamedTuple, TypeAlias

Numeric: TypeAlias = float | NDArray[np.float64]

# ==========================================
# Public API
# ==========================================
__all__ = [
    "calculate_airmass",
    "calculate_effective_area",
    "calculate_photon_energy",
    "calculate_total_throughput",
    "calculate_pixel_scale",
    "calculate_aperture_geometry",
    "calculate_sky_estimate_pixels",
    "convert_ab_to_wavelength_flux",
    "convert_vega_to_wavelength_flux",

    "calculate_point_source_rate",
    "calculate_extended_source_rate",
    "calculate_sky_background_rate",
    "calculate_peak_pixel_rate",

    "calculate_background_flatness_variance",
    "calculate_scintillation_fraction",
    "calculate_saturation_level",
    "NoiseTerms",
    "calculate_single_noise_components",
    "calculate_total_noise_components",
    "calculate_single_snr",
    "calculate_total_snr",
    "calculate_flatness_snr_ceiling",
    "solve_required_exposures",
    "calculate_saturation_time",
    "calculate_optimal_exposure_time"
]

# ==========================================
# Physical Constants (CGS System)
# ==========================================
# Astronomical flux F_lambda is conventionally in erg/s/cm²/Å.
# Constants are defined in CGS units to prevent unit mismatch.
PLANCK_CONSTANT_CGS = 6.62607015e-27  # erg·s
SPEED_OF_LIGHT_CGS = 2.99792458e10    # cm/s
ARCSEC_PER_RADIAN = 206264.80624709636 # 180 * 3600 / pi

# math.erf over arrays as well as scalars; numpy has no erf of its own and
# scipy is not a dependency.
_erf_ufunc = np.vectorize(math.erf, otypes=[float])


def _erf(x: Numeric) -> Numeric:
    result = _erf_ufunc(x)
    return float(result) if np.ndim(result) == 0 else result

# ==========================================
# Stage 2: Physical & Environmental Conversions
# ==========================================

def calculate_airmass(zenith_angle_deg: Numeric) -> Numeric:
    """
    Calculate airmass from the zenith angle with Kasten & Young (1989).

    Corresponds to ATBD Section 4.1.1:
        X = 1 / (cos z + 0.50572 * (96.07995 - z)^-1.6364),  z in degrees

    The plane-parallel secant this replaced is within 0.3% of it up to z = 60
    and 1.3% at 75, but diverges at the horizon where the real atmosphere's
    curvature keeps the path finite: 11.5 against 10.3 at z = 85, and 57 against
    26 at z = 89. Kasten & Young stays finite (about 38) at z = 90, so the
    caller's clamp only has to keep z inside [0, 90]. At the zenith it gives
    0.9997 rather than exactly 1, an extinction difference of well under a
    millimagnitude.

    Parameters
    ----------
    zenith_angle_deg : Numeric
        Zenith angle in degrees [deg], 0 to 90.

    Returns
    -------
    Numeric
        Airmass (X) [dimensionless].
    """
    zenith_rad = np.radians(zenith_angle_deg)
    return 1.0 / (np.cos(zenith_rad) + 0.50572 * (96.07995 - zenith_angle_deg) ** -1.6364)

def calculate_effective_area(
    primary_mirror_diameter: Numeric, 
    secondary_mirror_diameter: Numeric
) -> Numeric:
    """
    Calculate the effective collecting area accounting for secondary mirror obscuration.

    Corresponds to ATBD Section 4.1.3: A_eff = (π/4) * (D_pri² - D_sec²).

    Parameters
    ----------
    primary_mirror_diameter : Numeric
        Primary mirror diameter (D_pri) [m].
    secondary_mirror_diameter : Numeric
        Secondary mirror diameter (D_sec) [m].

    Returns
    -------
    Numeric
        Effective collecting area (A_eff) [m²].
    """
    return (np.pi / 4.0) * (primary_mirror_diameter**2 - secondary_mirror_diameter**2)

def calculate_photon_energy(central_wavelength_nm: Numeric) -> Numeric:
    """
    Calculate the energy of a single photon at the central wavelength.

    Corresponds to ATBD Section 4.1.3: E_p = (h * c) / lambda_c.

    Parameters
    ----------
    central_wavelength_nm : Numeric
        Central wavelength (lambda_c) [nm].

    Returns
    -------
    Numeric
        Photon energy (E_p) [erg].
    """
    # Convert wavelength from nm to cm (1 nm = 1e-7 cm)
    wavelength_cm = central_wavelength_nm * 1e-7
    return (PLANCK_CONSTANT_CGS * SPEED_OF_LIGHT_CGS) / wavelength_cm

def calculate_total_throughput(
    optical_throughput: Numeric,
    filter_transmission: Numeric,
    quantum_efficiency: Numeric
) -> Numeric:
    """
    Calculate total system optical efficiency.

    Corresponds to ATBD Section 4.1.3: T_sys = R_opt * T_filt * QE.

    Parameters
    ----------
    optical_throughput : Numeric
        Optical system throughput (R_opt) [dimensionless, 0.0-1.0].
    filter_transmission : Numeric
        Filter transmission efficiency (T_filt) [dimensionless, 0.0-1.0].
    quantum_efficiency : Numeric
        Detector quantum efficiency (QE) [dimensionless, 0.0-1.0].

    Returns
    -------
    Numeric
        Total throughput (T_sys) [dimensionless, 0.0-1.0].
    """
    return optical_throughput * filter_transmission * quantum_efficiency

def calculate_pixel_scale(
    pixel_pitch_um: Numeric, 
    focal_length_m: Numeric
) -> Numeric:
    """
    Calculate the spatial resolution per pixel (pixel scale).

    Corresponds to ATBD Section 4.1.3: S_pixel = 206265 * (p_pixel / f_sys).

    Parameters
    ----------
    pixel_pitch_um : Numeric
        Physical pixel pitch (p_pixel) [µm].
    focal_length_m : Numeric
        Telescope focal length (f_sys) [m].

    Returns
    -------
    Numeric
        Pixel scale (S_pixel) [arcsec/pix].
    """
    # Convert pixel_pitch from µm to m (1 µm = 1e-6 m)
    pixel_pitch_m = pixel_pitch_um * 1e-6
    return ARCSEC_PER_RADIAN * (pixel_pitch_m / focal_length_m)

def calculate_aperture_geometry(
    aperture_factor: Numeric,
    total_fwhm: Numeric,
    pixel_scale: Numeric
) -> tuple[Numeric, Numeric]:
    """
    Calculate the number of pixels in the aperture and the enclosed flux fraction.

    Corresponds to ATBD Section 4.2.1:
    N_pix = π * (k_ap * FWHM_tot)² / S_pixel²
    f_enc = 1 - 2^(-4 * k_ap²)

    Parameters
    ----------
    aperture_factor : Numeric
        Photometric aperture multiplier factor (k_ap) [dimensionless]. The schema
        gives it no default; both shipped clients send 0.85, for the reason in
        ATBD 5.2.
    total_fwhm : Numeric
        Total combined FWHM (FWHM_tot) [arcsec].
    pixel_scale : Numeric
        Pixel scale (S_pixel) [arcsec/pix].

    Returns
    -------
    tuple[Numeric, Numeric]
        (num_pixels_aperture, enclosed_flux_fraction) -> (N_pix [count], f_enc [dimensionless]).
    """
    aperture_radius_arcsec = aperture_factor * total_fwhm
    num_pixels = (np.pi * (aperture_radius_arcsec**2)) / (pixel_scale**2)
    enclosed_flux = 1.0 - (2.0 ** (-4.0 * (aperture_factor**2)))
    
    return num_pixels, enclosed_flux

# Variance of the median of n samples, relative to the variance of their mean,
# in the large-n Gaussian limit. Pipelines almost always reduce the annulus with
# a median (or a sigma-clipped one, which behaves much like it) to keep faint
# neighbours out, and pay this for the privilege.
MEDIAN_VARIANCE_PENALTY = np.pi / 2.0

def calculate_sky_estimate_pixels(
    num_pixels_aperture: Numeric,
    inner_factor: Numeric,
    outer_factor: Numeric,
    total_fwhm: Numeric,
    pixel_scale: Numeric,
    estimator: str = "median"
) -> Numeric:
    """
    Calculate the pixel-equivalent noise cost of estimating the sky in an annulus.

    Corresponds to ATBD Section 4.3.2:
    N_ann = pi * ((k_out * FWHM_tot)^2 - (k_in * FWHM_tot)^2) / S_pixel^2
    N_est = c * N_pix^2 / N_ann,  c = pi/2 for a median, 1 for a mean

    The sky removed from an aperture is not the true sky but an estimate of it,
    and the estimate's own error is subtracted from every one of the N_pix
    pixels at once. So it enters the variance N_pix times, on top of the N_pix
    it already contributes through the annulus average -- hence N_pix squared.
    The result is returned as a pixel count because the term carries the same
    per-pixel variance as the aperture itself: a caller adds it to N_pix and
    changes nothing else.

    Parameters
    ----------
    num_pixels_aperture : Numeric
        Number of pixels in the photometric aperture (N_pix) [count].
    inner_factor : Numeric
        Annulus inner radius as a multiple of FWHM_tot (k_in) [dimensionless].
    outer_factor : Numeric
        Annulus outer radius as a multiple of FWHM_tot (k_out) [dimensionless].
    total_fwhm : Numeric
        Total combined FWHM (FWHM_tot) [arcsec].
    pixel_scale : Numeric
        Pixel scale (S_pixel) [arcsec/pix].
    estimator : str
        "median" or "mean" -- how the annulus is reduced to one sky value.

    Returns
    -------
    Numeric
        Pixel-equivalent noise cost of the sky estimate (N_est) [count].
    """
    if estimator not in ("median", "mean"):
        raise ValueError(f"Unknown sky estimator: {estimator!r}")

    num_pixels_annulus = (
        np.pi * ((outer_factor * total_fwhm) ** 2 - (inner_factor * total_fwhm) ** 2)
    ) / (pixel_scale ** 2)

    penalty = MEDIAN_VARIANCE_PENALTY if estimator == "median" else 1.0

    return penalty * (num_pixels_aperture ** 2) / num_pixels_annulus

def convert_vega_to_wavelength_flux(
    target_mag: Numeric, 
    zero_point_flux: Numeric
) -> Numeric:
    """
    Convert Vega magnitude to Top-of-Atmosphere wavelength flux density (F_lambda).

    Corresponds to ATBD Section 4.1.4: F_lambda = F_zp * 10^(-0.4 * m_target).
    """
    return zero_point_flux * (10.0 ** (-0.4 * target_mag))


def convert_ab_to_wavelength_flux(
    ab_mag: Numeric, 
    central_wavelength_nm: Numeric
) -> Numeric:
    """
    Convert AB magnitude to Top-of-Atmosphere wavelength flux density (F_lambda).

    Corresponds to ATBD Section 4.1.4:
    F_nu = 3631 * 10^(-0.4 * m_AB) [Jy]
    F_lambda = F_nu * (c / lambda_c²) [erg/s/cm²/Å]
    """
    # 1 Jy = 1e-23 erg/s/cm²/Hz
    f_nu_jy = 3631.0 * (10.0 ** (-0.4 * ab_mag))
    f_nu_cgs = f_nu_jy * 1e-23  # erg/s/cm²/Hz
    
    # Convert wavelength from nm to Ångström (1 nm = 10 Å)
    wavelength_angstrom = central_wavelength_nm * 10.0
    
    # Speed of light in Å/s (1 cm = 1e8 Å)
    c_angstrom = SPEED_OF_LIGHT_CGS * 1e8
    
    # F_lambda = F_nu * (c / lambda²)
    return f_nu_cgs * (c_angstrom / (wavelength_angstrom**2))

# ==========================================
# Stage 3: Photoelectron Count Rates
# ==========================================

def _collected_electron_rate(
    f_lambda: Numeric,
    filter_bandwidth: Numeric,
    effective_area: Numeric,
    photon_energy: Numeric,
    total_throughput: Numeric
) -> Numeric:
    """
    (Private) Convert flux *arriving at the aperture* into photoelectrons.

    No atmosphere appears here. This is only the telescope and the detector: the
    bandpass the flux is collected over, the area collecting it, the energy of one
    photon, and the fraction of them that become electrons.

    Whether the atmosphere has already taken its cut is the caller's business,
    and the two callers answer differently — see _calculate_base_electron_rate
    for light that arrives from outside, and calculate_sky_background_rate for
    light that does not.

    Parameters
    ----------
    f_lambda : Numeric
        Wavelength flux density at the aperture [erg/s/cm²/Å].
    filter_bandwidth : Numeric
        Effective spectral bandwidth [nm].
    effective_area : Numeric
        Effective collecting area of the telescope [m²].
    photon_energy : Numeric
        Energy of a single photon at central wavelength [erg].
    total_throughput : Numeric
        Combined system optical efficiency [dimensionless, 0.0-1.0].

    Returns
    -------
    Numeric
        Photoelectron generation rate before geometric scaling.
    """
    # Convert effective area from m² to cm²
    effective_area_cm2 = effective_area * 1e4

    # Convert filter bandwidth from nm to Ångströms (1 nm = 10 Å)
    filter_bandwidth_angstrom = filter_bandwidth * 10.0

    return (f_lambda * filter_bandwidth_angstrom * effective_area_cm2
            * (1.0 / photon_energy) * total_throughput)

def _calculate_base_electron_rate(
    f_lambda: Numeric,
    extinction_coeff: Numeric,
    airmass: Numeric,
    filter_bandwidth: Numeric,
    effective_area: Numeric,
    photon_energy: Numeric,
    total_throughput: Numeric
) -> Numeric:
    """
    (Private) Calculate the base photoelectron generation rate for light from outside.

    Corresponds to ATBD Section 4.2.2.
    It applies atmospheric extinction to the Top-of-Atmosphere (TOA) flux and
    converts the arriving energy into photoelectrons using system efficiencies.

    Only for sources above the atmosphere — stars and galaxies alike, since a
    galaxy's surface brightness is just as much a TOA quantity as a star's total
    flux. The sky background is not one of these and must not come through here.

    Parameters
    ----------
    f_lambda : Numeric
        TOA wavelength flux density [erg/s/cm²/Å].
    extinction_coeff : Numeric
        Atmospheric attenuation per unit airmass [mag/airmass].
    airmass : Numeric
        Airmass of the target, from calculate_airmass [dimensionless].
    filter_bandwidth : Numeric
        Effective spectral bandwidth [nm].
    effective_area : Numeric
        Effective collecting area of the telescope [m²].
    photon_energy : Numeric
        Energy of a single photon at central wavelength [erg].
    total_throughput : Numeric
        Combined system optical efficiency [dimensionless, 0.0-1.0].

    Returns
    -------
    Numeric
        Base photoelectron generation rate before geometric scaling.
    """
    extinction_mag = extinction_coeff * airmass
    arriving_flux = f_lambda * (10.0 ** (-0.4 * extinction_mag))

    return _collected_electron_rate(
        arriving_flux, filter_bandwidth, effective_area, photon_energy, total_throughput
    )

def calculate_point_source_rate(
    f_lambda_total: Numeric,
    extinction_coeff: Numeric,
    airmass: Numeric,
    filter_bandwidth: Numeric,
    effective_area: Numeric,
    photon_energy: Numeric,
    total_throughput: Numeric,
    enclosed_flux_fraction: Numeric
) -> Numeric:
    """
    Calculate the photoelectron count rate for a point source target.

    Corresponds to ATBD Section 4.2.2 (A). 
    For point sources, f_lambda represents the total flux. 
    The base rate is scaled by the dimensionless enclosed flux fraction (f_enc).
    """
    base_rate = _calculate_base_electron_rate(
        f_lambda_total, extinction_coeff, airmass, filter_bandwidth, 
        effective_area, photon_energy, total_throughput
    )
    return base_rate * enclosed_flux_fraction

def calculate_extended_source_rate(
    f_lambda_surface: Numeric,
    extinction_coeff: Numeric,
    airmass: Numeric,
    filter_bandwidth: Numeric,
    effective_area: Numeric,
    photon_energy: Numeric,
    total_throughput: Numeric,
    num_pixels_aperture: Numeric,
    pixel_scale: Numeric
) -> Numeric:
    """
    Calculate the photoelectron count rate for an extended source target.

    Corresponds to ATBD Section 4.2.2 (B). 
    For extended sources, f_lambda represents surface flux density (per arcsec²). 
    The base rate is scaled by the total aperture area in arcsec².
    """
    base_rate = _calculate_base_electron_rate(
        f_lambda_surface, extinction_coeff, airmass, filter_bandwidth, 
        effective_area, photon_energy, total_throughput
    )
    aperture_area = num_pixels_aperture * (pixel_scale ** 2.0)
    return base_rate * aperture_area

def calculate_sky_background_rate(
    f_lambda_sky: Numeric,
    filter_bandwidth: Numeric,
    effective_area: Numeric,
    photon_energy: Numeric,
    total_throughput: Numeric,
    pixel_scale: Numeric
) -> Numeric:
    """
    Calculate the photoelectron count rate generated by the sky background per pixel.

    Corresponds to ATBD Section 4.2.2 (C).
    The sky brightness is treated as a surface flux density, scaled by the area of a
    single pixel.

    Takes no extinction and no airmass, deliberately. Every other rate in this module
    describes light crossing the atmosphere to reach us, and is dimmed by
    10^(-0.4 k X) on the way. The sky is not crossing anything: mu_sky comes from
    mu_dark, which is a brightness someone measured from the ground, through the very
    atmosphere the coefficient describes. Attenuating it again counts the same
    atmosphere twice.

    Doing so also gets the sign wrong, which is how it was found. Sky surface
    brightness rises with airmass — a longer line of sight holds more emitting
    atmosphere — where an extinction factor can only ever make it fall. Against
    ESO's FORS2 model the sky is 17.6% brighter at airmass 1.5 and 31.8% brighter at
    airmass 2.0, and LCO's calculator holds it flat; the old behaviour here lost 6%
    and 12% respectively. Flat is the honest floor: it stops double-counting without
    claiming a van Rhijn geometry. See validation/test_eso.py. The brightening itself
    is in mu_sky, before it reaches here, where a site sets
    EnvironmentCondition.van_rhijn_share (moon.van_rhijn_factor; Lulin does).

    Parameters
    ----------
    f_lambda_sky : Numeric
        Sky surface flux density as observed from the ground [erg/s/cm²/Å/arcsec²].
    filter_bandwidth : Numeric
        Effective spectral bandwidth [nm].
    effective_area : Numeric
        Effective collecting area of the telescope [m²].
    photon_energy : Numeric
        Energy of a single photon at central wavelength [erg].
    total_throughput : Numeric
        Combined system optical efficiency [dimensionless, 0.0-1.0].
    pixel_scale : Numeric
        Spatial resolution per pixel [arcsec/pix].

    Returns
    -------
    Numeric
        Sky photoelectron count rate per pixel [e-/s/pix].
    """
    base_rate = _collected_electron_rate(
        f_lambda_sky, filter_bandwidth, effective_area, photon_energy, total_throughput
    )
    pixel_area = pixel_scale ** 2.0
    return base_rate * pixel_area

def calculate_peak_pixel_rate(
    source_count_rate: Numeric,
    total_fwhm: Numeric,
    pixel_scale: Numeric
) -> Numeric:
    """
    Calculate the peak photoelectron count rate hitting the central pixel.

    This function isolates the peak flux hitting a single pixel based on a 
    standard 2D Gaussian Point Spread Function (PSF) geometry. 
    It is required for evaluating the sensor saturation time limit (ATBD Section 4.3.3).

    Parameters
    ----------
    source_count_rate : Numeric
        Total detected photoelectron count rate from the target [e-/s].
    total_fwhm : Numeric
        Total spatial spreading FWHM [arcsec].
    pixel_scale : Numeric
        Spatial resolution per pixel [arcsec/pix].

    Returns
    -------
    Numeric
        Peak photoelectron count rate on the central pixel [e-/s/pix].
    """
    # For a Gaussian PSF, FWHM = 2 * sqrt(2 * ln(2)) * sigma. The fraction of the
    # flux on the central pixel, with the star centred on it, is the Gaussian
    # integrated over that square: erf(S / (2 * sqrt(2) * sigma))^2. The
    # small-pixel approximation S^2 / (2 * pi * sigma^2) this replaced overstated
    # it by 15% at SLT's 0.79"/pix under 1.4" seeing and 30% under 1.0", and can
    # exceed 1 when the pixel is wider than the PSF.
    sigma = total_fwhm / (2.0 * np.sqrt(2.0 * np.log(2.0)))
    half_width = pixel_scale / (2.0 * np.sqrt(2.0) * sigma)
    peak_fraction = _erf(half_width) ** 2.0
    return source_count_rate * peak_fraction

# ==========================================
# Stage 4: Final Output Metrics
# ==========================================

def calculate_background_flatness_variance(
    sky_count_rate: Numeric,
    exp_time: Numeric,
    num_pixels_aperture: Numeric,
    background_flatness_fraction: Numeric
) -> Numeric:
    """
    Calculate the noise floor from flat-field and background-gradient residuals.

    Corresponds to ATBD Section 4.3.1a.
    Measured against a real galaxy (NGC 3621, SLT r', 2026-09-02 — see
    validation/data/raw/_extended_2026-09-02/RESULT.md), aperture noise fits
    N_pix * (sky + RON^2) + (f * N_pix)^2, not just the first term. f was 2.0%
    of the per-frame background level there. Unlike every other term in this
    module, this one is not photon counting: it is a systematic fractional
    error in the background level, correlated across every pixel in the
    aperture rather than independent pixel to pixel, so it scales with N_pix
    itself (then squared for variance) rather than with sqrt(N_pix). At 1.5"
    radius it was undetectable; at 12" it made the predicted SNR optimistic by
    a factor of 2.

    Parameters
    ----------
    sky_count_rate : Numeric
        Background photoelectron count rate per pixel [e-/s/pix].
    exp_time : Numeric
        Integration time the background accumulated over [s]. The caller
        decides whether that is one frame or a whole stack — see
        calculate_single_snr and calculate_total_snr.
    num_pixels_aperture : Numeric
        Number of pixels in the photometric aperture (N_pix) [count]. Deliberately
        not N_pix + N_est: the fitted law was against the aperture alone, and the
        residual this term describes is a property of the aperture's own footprint
        on the flat, not of the separate annulus used to estimate the sky.
    background_flatness_fraction : Numeric
        Flat-field/background-gradient residual as a fraction of the background
        level (f) [dimensionless]. Zero reproduces the textbook CCD equation,
        which is what CASTOR computed until this term was added.

    Returns
    -------
    Numeric
        Flatness noise variance [e-²].
    """
    background_electrons = sky_count_rate * exp_time
    return (background_flatness_fraction * background_electrons * num_pixels_aperture) ** 2.0

# Young (1967) as restated by Osborn et al. (2015, MNRAS 452, 1707), eq. 7: the
# fractional scintillation of one exposure. 0.09 is Young's coefficient for a
# typical site; Osborn et al. find the median over real turbulence profiles
# about 1.5 times higher, so the default is the gentle end, not the pessimistic.
SCINTILLATION_COEFFICIENT_YOUNG = 0.09
# Scale height of the turbulence that drives scintillation [m] (Young 1967).
SCINTILLATION_SCALE_HEIGHT_M = 8000.0


def calculate_scintillation_fraction(
    primary_mirror_diameter: Numeric,
    airmass: Numeric,
    site_elevation_m: Numeric,
    single_exp_time: Numeric,
    coefficient: Numeric = SCINTILLATION_COEFFICIENT_YOUNG
) -> Numeric:
    """
    Calculate the fractional scintillation noise of one exposure (Young 1967).

    Corresponds to ATBD Section 4.3.1b:
        sigma_scint = C * D^(-2/3) * X^1.75 * exp(-h / 8000 m) * (2 t)^(-1/2)
    with D the aperture in centimetres, X the airmass, h the site's elevation
    and t the single-frame exposure in seconds.

    Unlike every other term this is not counting noise: it is the atmosphere
    focusing and defocusing the starlight itself, so its standard deviation is
    a fixed fraction of the signal. It is independent from frame to frame and
    averages down over a stack like photon noise does, so it sets no ceiling;
    what it caps is the SNR of one frame, at 1 / sigma_scint. That cap is in
    the hundreds for a small telescope at moderate airmass (SLT, X = 2, 15 s:
    about 400), so it matters for bright-star photometry and timing work and
    is invisible at the SNR of a faint transient.

    Parameters
    ----------
    primary_mirror_diameter : Numeric
        Telescope aperture (D) [m].
    airmass : Numeric
        Airmass of the target (X) [dimensionless].
    site_elevation_m : Numeric
        Observatory elevation above sea level (h) [m].
    single_exp_time : Numeric
        Integration time of one frame (t) [s].
    coefficient : Numeric
        Young's C [dimensionless]. 0 switches the term off.

    Returns
    -------
    Numeric
        Fractional scintillation of one frame's signal (sigma_scint) [dimensionless].
    """
    diameter_cm = primary_mirror_diameter * 100.0
    return (coefficient * diameter_cm ** (-2.0 / 3.0) * airmass ** 1.75
            * np.exp(-site_elevation_m / SCINTILLATION_SCALE_HEIGHT_M)
            / np.sqrt(2.0 * single_exp_time))


class NoiseTerms(NamedTuple):
    """
    The signal behind one SNR and every variance term that divides it.

    Each term is summed over the aperture rather than left per pixel, so the five
    variances can be compared with one another and with the signal directly.
    Returned by calculate_single_noise_components and
    calculate_total_noise_components, which calculate_single_snr and
    calculate_total_snr are built on: an SNR is `signal / sqrt(total_variance)`
    of exactly these values.

    Every field follows the shape of the inputs that formed it, so a term built
    only from constants stays a scalar beside the arrays of a time series (read
    noise is the usual one). np.broadcast_to lines them up.

    Attributes
    ----------
    signal : Numeric
        Source electrons in the aperture, Rate_src * t [e-].
    source_variance : Numeric
        Poisson variance of the source, Rate_src * t [e-²].
    sky_variance : Numeric
        Sky shot noise over the background pixels, N_bkg * Rate_sky * t [e-²].
    dark_variance : Numeric
        Dark-current shot noise, N_exp * N_bkg * R_dark * t_single [e-²].
    readout_variance : Numeric
        Read noise, N_exp * N_bkg * RON² [e-²].
    flatness_variance : Numeric
        Background flatness term, V_flat(t) of ATBD 4.3.1a [e-²].
    scintillation_variance : Numeric
        Scintillation, N_exp * (sigma_scint * Rate_src * t_single)², ATBD 4.3.1b [e-²].
    total_variance : Numeric
        The variance the SNR divides by [e-²]. It equals the sum of the six
        terms above to rounding, but is evaluated in the order the SNR always has
        been, so it, not that sum, is the one to take a square root of.
    num_pixels_background : Numeric
        N_bkg = N_pix + N_est, the pixel count each per-pixel term was
        multiplied by [count].
    """
    signal: Numeric
    source_variance: Numeric
    sky_variance: Numeric
    dark_variance: Numeric
    readout_variance: Numeric
    flatness_variance: Numeric
    scintillation_variance: Numeric
    total_variance: Numeric
    num_pixels_background: Numeric

def calculate_single_noise_components(
    source_count_rate: Numeric,
    sky_count_rate: Numeric,
    dark_current_rate: Numeric,
    readout_noise: Numeric,
    num_pixels_aperture: Numeric,
    single_exp_time: Numeric,
    num_pixels_sky_estimate: Numeric = 0.0,
    background_flatness_fraction: Numeric = 0.0,
    scintillation_fraction: Numeric = 0.0
) -> NoiseTerms:
    """
    Calculate the signal and each noise variance term of a single exposure frame.

    Corresponds to ATBD Sections 4.3.1 and 4.3.6.
    These are the terms calculate_single_snr divides into one number. A caller
    who needs to know why a frame has the SNR it has, or to combine frames some
    other way, needs them separately, and rebuilding them from the count rates
    would be the CCD equation implemented a second time.

    Parameters
    ----------
    ... (Shared parameters matched with calculate_single_snr) ...

    Returns
    -------
    NoiseTerms
        Signal [e-] and variance terms [e-²] for one frame (N_exp = 1).
    """
    # Signal = Source rate * time
    signal = source_count_rate * single_exp_time

    # Noise Variance Components, per pixel except the source's own
    source_variance = source_count_rate * single_exp_time
    sky_variance_pixel = sky_count_rate * single_exp_time
    dark_variance_pixel = dark_current_rate * single_exp_time
    readout_variance_pixel = readout_noise ** 2.0

    # Total Variance = Source + (N_pix + N_est) * (Sky + Dark + RON^2) + flatness.
    # N_est rides on the same per-pixel variance as the aperture, because what
    # the annulus measures is that same background. Flatness is not per-pixel
    # variance at all -- see calculate_background_flatness_variance -- so it is
    # added once, not multiplied by background_pixels.
    background_pixels = num_pixels_aperture + num_pixels_sky_estimate
    flatness_variance = calculate_background_flatness_variance(
        sky_count_rate, single_exp_time, num_pixels_aperture, background_flatness_fraction
    )
    # Summed as one expression, in the order it had before the terms were
    # returned, so that every SNR stays the same to the last bit. Adding the
    # aperture-summed terms below would round differently.
    # Scintillation goes last, so with it switched off (0.0) every bit is as before.
    scintillation_variance = (scintillation_fraction * signal) ** 2.0
    total_variance = (
        source_variance
        + background_pixels * (sky_variance_pixel + dark_variance_pixel + readout_variance_pixel)
        + flatness_variance
        + scintillation_variance
    )

    return NoiseTerms(
        signal=signal,
        source_variance=source_variance,
        sky_variance=background_pixels * sky_variance_pixel,
        dark_variance=background_pixels * dark_variance_pixel,
        readout_variance=background_pixels * readout_variance_pixel,
        flatness_variance=flatness_variance,
        scintillation_variance=scintillation_variance,
        total_variance=total_variance,
        num_pixels_background=background_pixels,
    )

def calculate_total_noise_components(
    source_count_rate: Numeric,
    sky_count_rate: Numeric,
    dark_current_rate: Numeric,
    readout_noise: Numeric,
    num_pixels_aperture: Numeric,
    single_exp_time: Numeric,
    total_exp_time: Numeric,
    num_exposures: Numeric,
    num_pixels_sky_estimate: Numeric = 0.0,
    background_flatness_fraction: Numeric = 0.0,
    scintillation_fraction: Numeric = 0.0
) -> NoiseTerms:
    """
    Calculate the signal and each noise variance term of a stack of exposures.

    Corresponds to ATBD Sections 4.3.1 and 4.3.6.
    The stacked counterpart of calculate_single_noise_components, and what
    calculate_total_snr divides into one number. Source and sky accumulate over
    the total time; dark current and read noise are charged once per frame;
    flatness is set by the stack's total background (ATBD 4.3.1a).

    Parameters
    ----------
    ... (Shared parameters matched with calculate_total_snr) ...

    Returns
    -------
    NoiseTerms
        Signal [e-] and variance terms [e-²] for the whole stack.
    """
    signal = source_count_rate * total_exp_time

    source_variance = source_count_rate * total_exp_time
    sky_variance_pixel = sky_count_rate * total_exp_time

    # Dark current and Readout Noise scale with the number of discrete frames
    dark_variance_frame = dark_current_rate * single_exp_time
    readout_variance_frame = readout_noise ** 2.0

    background_pixels = num_pixels_aperture + num_pixels_sky_estimate
    flatness_variance = calculate_background_flatness_variance(
        sky_count_rate, total_exp_time, num_pixels_aperture, background_flatness_fraction
    )
    # One expression in its original order, as in calculate_single_noise_components.
    # Scintillation is independent frame to frame, so each frame adds its own
    # (sigma_scint * frame signal)^2; it averages down with N like photon noise.
    scintillation_variance = num_exposures * (
        scintillation_fraction * source_count_rate * single_exp_time) ** 2.0
    total_variance = source_variance + (background_pixels * sky_variance_pixel) + \
                     (num_exposures * background_pixels * (dark_variance_frame + readout_variance_frame)) + \
                     flatness_variance + scintillation_variance

    return NoiseTerms(
        signal=signal,
        source_variance=source_variance,
        sky_variance=background_pixels * sky_variance_pixel,
        dark_variance=num_exposures * background_pixels * dark_variance_frame,
        readout_variance=num_exposures * background_pixels * readout_variance_frame,
        flatness_variance=flatness_variance,
        scintillation_variance=scintillation_variance,
        total_variance=total_variance,
        num_pixels_background=background_pixels,
    )

def calculate_single_snr(
    source_count_rate: Numeric,
    sky_count_rate: Numeric,
    dark_current_rate: Numeric,
    readout_noise: Numeric,
    num_pixels_aperture: Numeric,
    single_exp_time: Numeric,
    num_pixels_sky_estimate: Numeric = 0.0,
    background_flatness_fraction: Numeric = 0.0,
    scintillation_fraction: Numeric = 0.0
) -> Numeric:
    """
    Calculate the Signal-to-Noise Ratio (SNR) for a single exposure frame.

    Corresponds to ATBD Section 4.3.1.
    Calculates the signal from the source against the noise contributions from
    the source itself (Poisson noise), sky background, dark current, and readout
    noise. The terms themselves come from calculate_single_noise_components.

    Parameters
    ----------
    source_count_rate : Numeric
        Detected photoelectron count rate from the target [e-/s].
    sky_count_rate : Numeric
        Background photoelectron count rate per pixel [e-/s/pix].
    dark_current_rate : Numeric
        Thermal electron generation rate per pixel [e-/s/pix].
    readout_noise : Numeric
        Electronic noise introduced during readout [e-/pix].
    num_pixels_aperture : Numeric
        Number of pixels in the photometric aperture [count].
    single_exp_time : Numeric
        Integration time for the single exposure [s].
    num_pixels_sky_estimate : Numeric
        Pixel-equivalent cost of estimating the sky (N_est), from
        calculate_sky_estimate_pixels. Zero means the sky is taken as known
        exactly, which no real reduction achieves.
    background_flatness_fraction : Numeric
        Flat-field/background-gradient residual, see
        calculate_background_flatness_variance. Zero (the default) means not
        modelled, the behaviour before this term existed.
    scintillation_fraction : Numeric
        Fractional scintillation of this frame, from
        calculate_scintillation_fraction. Zero (the default) means not modelled.

    Returns
    -------
    Numeric
        Single exposure SNR [dimensionless].
    """
    terms = calculate_single_noise_components(
        source_count_rate, sky_count_rate, dark_current_rate, readout_noise,
        num_pixels_aperture, single_exp_time, num_pixels_sky_estimate,
        background_flatness_fraction, scintillation_fraction
    )
    return terms.signal / np.sqrt(terms.total_variance)

def calculate_total_snr(
    source_count_rate: Numeric,
    sky_count_rate: Numeric,
    dark_current_rate: Numeric,
    readout_noise: Numeric,
    num_pixels_aperture: Numeric,
    single_exp_time: Numeric,
    total_exp_time: Numeric,
    num_exposures: Numeric,
    num_pixels_sky_estimate: Numeric = 0.0,
    background_flatness_fraction: Numeric = 0.0,
    scintillation_fraction: Numeric = 0.0
) -> Numeric:
    """
    Calculate the Total Signal-to-Noise Ratio (SNR) across multiple exposures.

    Corresponds to ATBD Section 4.3.1.
    Aggregates the signal over the total exposure time and accounts for the
    accumulation of read noise across multiple frames. The terms themselves come
    from calculate_total_noise_components.

    Parameters
    ----------
    ... (Shared parameters matched with calculate_single_snr) ...
    total_exp_time : Numeric
        Cumulative integration time across all frames [s].
    num_exposures : Numeric
        Total number of exposure frames [count].
    num_pixels_sky_estimate : Numeric
        Pixel-equivalent cost of estimating the sky (N_est), from
        calculate_sky_estimate_pixels. It applies once per frame: each frame is
        sky-subtracted with its own estimate, so stacking averages the estimates
        down at the same rate as everything else.
    background_flatness_fraction : Numeric
        Flat-field/background-gradient residual, see
        calculate_background_flatness_variance. Unlike dark current and readout
        noise, this does not enter per frame: a fixed flat divides every frame
        of a night, so the fraction it leaves behind in a stack is set by the
        stack's total accumulated background, not by how many frames composed
        it. Zero (the default) means not modelled.

        That holds when every frame lands on the same pixels. A dithered stack
        moves the target across the flat between frames, so part of this
        residual decorrelates and averages down; the model does not know the
        dither pattern and keeps the undithered, pessimistic case. The 2%
        measured for SLT/DU934P came from undithered frames.
    scintillation_fraction : Numeric
        Fractional scintillation of one frame, from
        calculate_scintillation_fraction. Charged once per frame, so it
        averages down with the stack. Zero (the default) means not modelled.

    Returns
    -------
    Numeric
        Total stacked SNR [dimensionless].
    """
    terms = calculate_total_noise_components(
        source_count_rate, sky_count_rate, dark_current_rate, readout_noise,
        num_pixels_aperture, single_exp_time, total_exp_time, num_exposures,
        num_pixels_sky_estimate, background_flatness_fraction, scintillation_fraction
    )
    return terms.signal / np.sqrt(terms.total_variance)

def calculate_flatness_snr_ceiling(
    source_count_rate: Numeric,
    sky_count_rate: Numeric,
    num_pixels_aperture: Numeric,
    background_flatness_fraction: Numeric = 0.0
) -> Numeric:
    """
    Calculate the asymptotic SNR ceiling imposed by the background-flatness floor.

    The flatness residual (calculate_background_flatness_variance) is the one
    noise term that does not average down as exposures accumulate: it is a fixed
    fraction of the *total* stacked background, so its standard deviation grows
    in lockstep with the signal instead of with its square root. As the exposure
    count grows without bound every photon-counting term (source, sky, dark,
    readout) fades relative to the linearly growing signal, and the stacked SNR
    approaches a hard ceiling set by signal / flatness-noise alone:

        SNR_max = source_count_rate / (f * sky_count_rate * N_pix)

    which is independent of exposure time and frame count -- lengthening the
    stack scales signal and flatness noise together. Any target SNR at or above
    this value is unreachable no matter how many frames are taken.

    Parameters
    ----------
    source_count_rate : Numeric
        Detected photoelectron count rate from the target [e-/s].
    sky_count_rate : Numeric
        Background photoelectron count rate per pixel [e-/s/pix].
    num_pixels_aperture : Numeric
        Number of pixels in the photometric aperture (N_pix) [count]. This
        matches calculate_background_flatness_variance -- the aperture footprint,
        not the sky-estimate annulus.
    background_flatness_fraction : Numeric
        Flat-field/background-gradient residual as a fraction of the background
        level (f) [dimensionless]. Zero (the default) means no floor, so the
        ceiling is infinite and the classic sqrt(N) behaviour holds.

    Returns
    -------
    Numeric
        Asymptotic maximum stacked SNR. Infinite where there is no flatness
        floor (f = 0 or no background).
    """
    flatness_noise_rate = background_flatness_fraction * sky_count_rate * num_pixels_aperture
    with np.errstate(divide="ignore", invalid="ignore"):
        ceiling = np.divide(source_count_rate, flatness_noise_rate)
    # No floor (f = 0 or no background) leaves the ceiling unbounded.
    return np.where(np.asarray(flatness_noise_rate) > 0.0, ceiling, np.inf)

def solve_required_exposures(
    target_snr: Numeric,
    single_snr: Numeric,
    ceiling_snr: Numeric = np.inf
) -> Numeric:
    """
    Calculate the required number of exposures to reach a target SNR.

    Corresponds to ATBD Section 4.3.2. The stacked SNR follows

        SNR(N) = N * a / sqrt(N * L + N^2 * c)

    where `a` is the per-frame signal, `L` the per-frame variance from every term
    that averages down (source, sky, dark, readout), and `c` the per-frame
    contribution of the non-averaging flatness floor. Inverting for N gives

        N = target^2 * (1/single^2 - 1/ceiling^2) / (1 - target^2/ceiling^2)

    with `ceiling` the asymptotic SNR from calculate_flatness_snr_ceiling. When
    the ceiling is infinite (no flatness floor) the flatness terms vanish and
    this collapses to the classic N = (target/single)^2. When the target sits at
    or above the ceiling no finite N reaches it, and the result is +inf.

    Parameters
    ----------
    target_snr : Numeric
        Goal Signal-to-Noise Ratio [dimensionless].
    single_snr : Numeric
        SNR achieved in a single exposure [dimensionless].
    ceiling_snr : Numeric
        Asymptotic SNR ceiling from the background-flatness floor
        (calculate_flatness_snr_ceiling). Infinite (the default) reproduces the
        pure sqrt(N) accumulation for callers with no correlated background term.

    Returns
    -------
    Numeric
        Required number of exposures (exact float), or +inf when the target is
        at or above the flatness ceiling and therefore unreachable.
        Note: The scheduling layer should apply np.ceil() only after checking for
        an infinite (unreachable) result.
    """
    target_sq = np.square(target_snr)
    with np.errstate(divide="ignore", invalid="ignore"):
        # 1/ceiling^2 -> 0 as the ceiling grows without bound, recovering sqrt(N).
        inv_ceiling_sq = np.divide(1.0, np.square(ceiling_snr))
        denominator = 1.0 - target_sq * inv_ceiling_sq
        required = target_sq * (np.divide(1.0, np.square(single_snr)) - inv_ceiling_sq) / denominator
    # denominator <= 0 means the target is at or above the ceiling: unreachable.
    return np.where(np.asarray(denominator) > 0.0, required, np.inf)

def calculate_saturation_level(
    full_well_capacity: Numeric,
    readout_saturation_level: Numeric | None = None
) -> Numeric:
    """
    Calculate the pixel count at which a frame stops recording light faithfully.

    Corresponds to ATBD Section 4.3.4. The full well is only one ceiling: the
    readout chain often clips first. A 16-bit converter tops out at
    65535 ADU x gain, which for LOT/SOPHIA (0.92 e-/ADU) is 60292 e-, well under
    its 150000 e- well — and the end-to-end validation found exactly that clip in
    real frames (ATBD 5.3). Whichever comes first is the one that saturates.

    Parameters
    ----------
    full_well_capacity : Numeric
        Charge a pixel holds [e-].
    readout_saturation_level : Numeric or None
        Count where the readout clips or leaves its linear range [e-], or None
        when it is not known, in which case the full well alone sets the limit.

    Returns
    -------
    Numeric
        Saturation level [e-].
    """
    if readout_saturation_level is None:
        return full_well_capacity
    return np.minimum(full_well_capacity, readout_saturation_level)


def calculate_saturation_time(
    full_well_capacity: Numeric,
    peak_pixel_rate: Numeric,
    sky_count_rate: Numeric,
    dark_current_rate: Numeric
) -> Numeric:
    """
    Calculate the time limit before a single pixel reaches its Full Well Capacity.

    Corresponds to ATBD Section 4.3.3.
    Evaluates the combined flux of the target peak, sky background, and dark current.

    Parameters
    ----------
    full_well_capacity : Numeric
        Count per pixel at which the frame saturates [e-]: the full well, or
        the lower readout clip from calculate_saturation_level.
    peak_pixel_rate : Numeric
        Peak photoelectron count rate on the central pixel [e-/s/pix].
    sky_count_rate : Numeric
        Background photoelectron count rate per pixel [e-/s/pix].
    dark_current_rate : Numeric
        Thermal electron generation rate per pixel [e-/s/pix].

    Returns
    -------
    Numeric
        Saturation time limit (t_sat) [s].
    """
    total_pixel_rate = peak_pixel_rate + sky_count_rate + dark_current_rate
    return full_well_capacity / total_pixel_rate

def calculate_optimal_exposure_time(
    sky_count_rate: Numeric,
    dark_current_rate: Numeric,
    readout_noise: Numeric,
    background_dominance_factor: Numeric = 1.0
) -> Numeric:
    """
    Calculate the "background-limited" single exposure time.

    This is the single-exposure integration time at which the combined shot
    noise from sky background + dark current reaches
    `background_dominance_factor` times the fixed per-frame readout noise, per
    pixel — at the default 1.0, the point where it just overtakes it. Past
    this point, read noise costs less than the penalty that factor leaves
    (ATBD 4.3.5), which bounds what lengthening a single exposure further can
    still gain per unit of *total* integration time (splitting a fixed total
    exposure into more sub-frames of at least this length costs no more than
    that penalty) — so once it is small, it becomes more efficient to add more
    exposures than to keep extending a single one. It is a noise crossover,
    not a recommended exposure length: saturation, tracking, cosmic rays,
    overhead, and the intended observing strategy must also be considered.

    Derived from a standard-deviation ratio between the two noise sources:
    background shot noise reaches `background_dominance_factor` times the
    readout noise once

        sqrt((sky_count_rate + dark_current_rate) * t_opt) = background_dominance_factor * readout_noise

    which solves to:

        t_opt = (background_dominance_factor * readout_noise)² / (sky_count_rate + dark_current_rate)

    Parameters
    ----------
    sky_count_rate : Numeric
        Background photoelectron count rate per pixel [e-/s/pix].
    dark_current_rate : Numeric
        Thermal electron generation rate per pixel [e-/s/pix].
    readout_noise : Numeric
        Electronic noise introduced during readout [e-/pix].
    background_dominance_factor : Numeric, optional
        Desired ratio of (sky + dark) shot-noise stddev to readout-noise
        stddev, by default 1.0 — the literal crossover point where
        background noise just overtakes readout noise. Values > 1.0 push
        readout noise further into negligibility at the cost of a longer
        single exposure (more saturation / tracking / cosmic-ray risk).
        Provisional default — not yet backed by a specific reference
        guideline, revisit before relying on it for real observation
        planning. `run_calculation` and `run_batch_calculation` both pass
        the request's `options.background_dominance_factor`, whose default
        is this same 1.0; ATBD 4.3.5 gives the read-noise penalty each k
        leaves.

    Returns
    -------
    Numeric
        Background/read-noise crossover time (t_opt) [s].
    """
    background_rate = sky_count_rate + dark_current_rate
    return ((background_dominance_factor * readout_noise) ** 2.0) / background_rate
