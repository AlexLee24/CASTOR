import math
from datetime import timezone
import numpy as np

from castor import schema
from castor import physics
from castor import moon

__all__ = ["run_calculation"]

BrightnessType = (
    schema.VegaMagnitude | 
    schema.ABMagnitude | 
    schema.JanskyFlux | 
    schema.WavelengthFlux
)

def _unify_flux(
    brightness: BrightnessType,
    central_wavelength: float
) -> float:
    """
    Converts every different input brightness type into a unified Top-of-Atmosphere (TOA)
    F_lambda (erg/s/cm²/Å). A clean showcase of how powerful match/case destructuring can be.
    """
    match brightness:
        case schema.VegaMagnitude(target_mag=mag, zero_point_flux=zp):
            return float(physics.convert_vega_to_wavelength_flux(mag, zp))
            
        case schema.ABMagnitude(target_mag=mag):
            return float(physics.convert_ab_to_wavelength_flux(mag, central_wavelength))
            
        case schema.JanskyFlux(flux_value=jy):
            # 1 Jy = 10^-23 erg/s/cm²/Hz
            f_nu_cgs = jy * 1e-23
            wl_angstrom = central_wavelength * 10.0
            c_angstrom = physics.SPEED_OF_LIGHT_CGS * 1e8
            return float(f_nu_cgs * (c_angstrom / (wl_angstrom ** 2.0)))
            
        case schema.WavelengthFlux(flux_value=fl):
            return float(fl)
            
        case _:
            raise ValueError(f"Unknown brightness type: {type(brightness)}")

def _noise_components(
    terms: physics.NoiseTerms,
    exp_time: float,
    num_exposures: int
) -> schema.NoiseComponents:
    """
    Packages one NoiseTerms into its response block. The two share their field
    names, so nothing here renames or recomputes a term.
    """
    return schema.NoiseComponents(
        exp_time=exp_time,
        num_exposures=num_exposures,
        **{field: float(value) for field, value in terms._asdict().items()}
    )

# Sun altitudes the sky model stops describing: below ASTRONOMICAL_NIGHT_DEG the
# sky is the night sky mu_dark + moon + zodiacal light; between it and the
# horizon twilight adds scattered sunlight the model leaves out; above the
# horizon it is day.
ASTRONOMICAL_NIGHT_DEG = -18.0


def sun_warnings(sun_elevation_deg: float) -> list[str]:
    """The warning, if any, that the Sun's altitude puts on a night-sky result."""
    if sun_elevation_deg > 0.0:
        return [f"The Sun is up (elevation {sun_elevation_deg:.1f}°): the daytime sky is not "
                "modelled, so the sky is far brighter and the SNR far lower than shown."]
    if sun_elevation_deg > ASTRONOMICAL_NIGHT_DEG:
        return [f"Twilight (Sun at {sun_elevation_deg:.1f}°): scattered sunlight is not modelled, "
                "so the sky is brighter and the SNR lower than shown."]
    return []


def run_calculation(request: schema.ObservationRequest) -> schema.ObservationResponse:
    """
    CASTOR core calculation pipeline.
    Follows the pure-function principle f(input) = output: stateless and safe under high concurrency.
    """
    inst = request.instrument
    tgt = request.target
    env = request.environment
    opt = request.options

    obs_time_iso = env.observing_time_utc.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    geometry = moon.get_moon_and_target_geometry(
        target_ra=tgt.ra,
        target_dec=tgt.dec,
        obs_time_utc=obs_time_iso,
        lon=env.location.longitude_deg,
        lat=env.location.latitude_deg,
        elevation=env.location.elevation_m
    )
    alpha, rho, z_moon, z_target = geometry
    sun_elevation = float(moon.get_sun_elevation(
        obs_time_utc=obs_time_iso,
        lon=env.location.longitude_deg,
        lat=env.location.latitude_deg,
        elevation=env.location.elevation_m
    ))

    # Kasten & Young is finite at the horizon; the clamp only keeps a target
    # below it inside the formula's domain (and away from negative zenith noise).
    z_target_safe = min(max(float(z_target), 0.0), 90.0)
    airmass = float(physics.calculate_airmass(z_target_safe))
    
    # auto_calc_background only decides whether to layer the real-time moon/geometry
    # contribution on top of mu_dark — in both modes, mu_dark is a required baseline value
    # and is never derived automatically.
    if env.auto_calc_background:
        mu_sky = moon.calculate_sky_brightness(
            target_ra=tgt.ra, target_dec=tgt.dec,
            obs_time_utc=obs_time_iso,
            mu_dark=env.mu_dark,
            extinction_coeff=env.extinction_coeff,
            lon=env.location.longitude_deg, lat=env.location.latitude_deg,
            elevation=env.location.elevation_m,
            zodiacal_share=env.zodiacal_share,
            moon_scale=env.moon_scale, moon_extinction_coeff=env.moon_extinction_coeff,
            van_rhijn_share=env.van_rhijn_share,
            geometry=geometry
        )
    else:
        # zodiacal_share is independent of the moon: it completes mu_dark into
        # the actual moonless sky whether or not lunar scattering is being
        # modelled, so it applies here too — see moon.apply_zodiacal_baseline.
        mu_sky = moon.apply_zodiacal_baseline(
            env.mu_dark, tgt.ra, tgt.dec, env.zodiacal_share,
            moon.van_rhijn_factor(z_target_safe, env.extinction_coeff, env.van_rhijn_share)
        )

    eff_area = float(physics.calculate_effective_area(
        inst.telescope.primary_mirror_diameter, 
        inst.telescope.secondary_mirror_diameter
    ))
    photon_energy = float(physics.calculate_photon_energy(inst.optic_filter.central_wavelength))
    # throughput_correction is an overall correction multiplier for when the loss can't be
    # broken down into optical_throughput / filter_transmission / quantum_efficiency
    # individually; it's applied on top of the product of all three.
    total_throughput = float(physics.calculate_total_throughput(
        inst.telescope.optical_throughput,
        inst.optic_filter.filter_transmission,
        inst.camera.quantum_efficiency
    )) * inst.throughput_correction
    pixel_scale = float(physics.calculate_pixel_scale(inst.camera.pixel_pitch, inst.telescope.focal_length))
    total_fwhm = env.total_fwhm
    
    n_pix, f_enc = physics.calculate_aperture_geometry(opt.aperture_factor, total_fwhm, pixel_scale)
    n_pix, f_enc = float(n_pix), float(f_enc)

    # The sky subtracted from the aperture is an estimate made in the annulus, and
    # its error lands on every aperture pixel at once. Without an annulus there is
    # nothing to estimate from, so the cost is zero and the sky is taken as exact.
    n_est = 0.0
    if opt.sky_annulus is not None:
        n_est = float(physics.calculate_sky_estimate_pixels(
            n_pix,
            opt.sky_annulus.inner_factor, opt.sky_annulus.outer_factor,
            total_fwhm, pixel_scale, opt.sky_annulus.estimator
        ))

    f_lambda_target = _unify_flux(tgt.brightness, inst.optic_filter.central_wavelength)
    
    f_lambda_sky = float(physics.convert_ab_to_wavelength_flux(mu_sky, inst.optic_filter.central_wavelength))

    # Compute the sky background count rate. No extinction term: mu_sky was
    # measured from the ground, so the atmosphere is already in it (ATBD 4.2.2 C).
    sky_rate = float(physics.calculate_sky_background_rate(
        f_lambda_sky,
        inst.optic_filter.filter_bandwidth, eff_area, photon_energy, total_throughput, pixel_scale
    ))

    # Branch the calculation based on target morphology. Each also says what its
    # brightest pixel is: saturation is a property of the target and the optics, so
    # it must not move when the photometric aperture drawn around them changes.
    match tgt.morphology:
        case schema.PointMorphology():
            source_rate = float(physics.calculate_point_source_rate(
                f_lambda_target, env.extinction_coeff, airmass,
                inst.optic_filter.filter_bandwidth, eff_area, photon_energy, total_throughput, f_enc
            ))
            # Divide f_enc back out: calculate_peak_pixel_rate wants the star's whole
            # flux, and source_rate is only the part the aperture kept.
            peak_rate = float(physics.calculate_peak_pixel_rate(
                source_rate / f_enc, total_fwhm, pixel_scale
            ))
        case schema.ExtendedMorphology():
            source_rate = float(physics.calculate_extended_source_rate(
                f_lambda_target, env.extinction_coeff, airmass,
                inst.optic_filter.filter_bandwidth, eff_area, photon_energy, total_throughput, n_pix, pixel_scale
            ))
            # No PSF peak to find: the model holds surface brightness uniform, so
            # every pixel in the aperture sees the same rate as every other.
            peak_rate = source_rate / n_pix
        case _:
            raise ValueError("Unknown target morphology")
    # A typical night's thin cloud dims the target, not the measured sky (schema: transparency).
    source_rate *= env.transparency
    peak_rate *= env.transparency

    # Scintillation of one frame of t_single, charged per frame (ATBD 4.3.1b).
    scint = float(physics.calculate_scintillation_fraction(
        inst.telescope.primary_mirror_diameter, airmass, env.location.elevation_m,
        opt.single_exp_time, env.scintillation_coefficient
    ))

    single_snr = float(physics.calculate_single_snr(
        source_count_rate=source_rate,
        sky_count_rate=sky_rate,
        dark_current_rate=inst.camera.dark_current_rate,
        readout_noise=inst.camera.readout_noise,
        num_pixels_aperture=n_pix,
        single_exp_time=opt.single_exp_time,
        num_pixels_sky_estimate=n_est,
        background_flatness_fraction=inst.camera.background_flatness_fraction,
        scintillation_fraction=scint
    ))

    # The flatness floor does not average down, so the stack has a hard SNR
    # ceiling. Infinite when the camera has no flatness term (f = 0), in which
    # case the response reports None and the solver keeps its sqrt(N) behaviour.
    snr_ceiling = float(physics.calculate_flatness_snr_ceiling(
        source_rate, sky_rate, n_pix, inst.camera.background_flatness_fraction
    ))
    snr_ceiling_out = snr_ceiling if math.isfinite(snr_ceiling) else None

    warnings: list[str] = []

    match opt:
        case schema.SolveForSNR(num_exposures=n_exp):
            num_exposures = n_exp
            total_exp_time = opt.single_exp_time * n_exp
            total_snr = float(physics.calculate_total_snr(
                source_rate, sky_rate, inst.camera.dark_current_rate, inst.camera.readout_noise,
                n_pix, opt.single_exp_time, total_exp_time, n_exp, n_est,
                inst.camera.background_flatness_fraction, scint
            ))
            final_req_exposures = None # req_exposures isn't returned in SolveForSNR mode
            target_reachable = None    # no target is solved for in this mode

        case schema.SolveForTime(target_snr=t_snr):
            req_exp_float = float(physics.solve_required_exposures(t_snr, single_snr, snr_ceiling))

            if math.isinf(req_exp_float):
                # Target sits at or above the flatness ceiling: no finite count
                # reaches it. Report the asymptotic best and say so; with no stack,
                # there is no total time or total noise to report either.
                target_reachable = False
                final_req_exposures = None
                num_exposures = None
                total_exp_time = None
                total_snr = snr_ceiling
                warnings.append(
                    f"Target SNR {t_snr:g} is at or above the background-flatness ceiling "
                    f"{snr_ceiling:.2f}; no exposure count reaches it."
                )
            else:
                target_reachable = True
                final_req_exposures = int(math.ceil(req_exp_float))
                num_exposures = final_req_exposures
                total_exp_time = opt.single_exp_time * final_req_exposures

                total_snr = float(physics.calculate_total_snr(
                    source_rate, sky_rate, inst.camera.dark_current_rate, inst.camera.readout_noise,
                    n_pix, opt.single_exp_time, total_exp_time, final_req_exposures, n_est,
                    inst.camera.background_flatness_fraction, scint
                ))

        case _:
            raise ValueError("Unknown calculation option")

    # The terms each SNR above was divided from, kept so a caller never has to
    # rebuild the CCD equation from the rates. Same inputs as the two SNR calls,
    # so signal / sqrt(total_variance) gives back each SNR exactly.
    single_noise = physics.calculate_single_noise_components(
        source_rate, sky_rate, inst.camera.dark_current_rate, inst.camera.readout_noise,
        n_pix, opt.single_exp_time, n_est, inst.camera.background_flatness_fraction, scint
    )
    total_noise = None if total_exp_time is None else physics.calculate_total_noise_components(
        source_rate, sky_rate, inst.camera.dark_current_rate, inst.camera.readout_noise,
        n_pix, opt.single_exp_time, total_exp_time, num_exposures, n_est,
        inst.camera.background_flatness_fraction, scint
    )

    saturation_level = float(physics.calculate_saturation_level(
        inst.camera.full_well_capacity, inst.camera.readout_saturation_level
    ))
    t_sat = float(physics.calculate_saturation_time(
        saturation_level, peak_rate, sky_rate, inst.camera.dark_current_rate
    ))

    # k is the caller's choice of how far background must outweigh read noise. It
    # moves t_opt and nothing else: SNR is computed at the single_exp_time asked for,
    # not at t_opt. Omitted, it is 1.0, the crossover — see ATBD 4.3.5.
    t_opt = float(physics.calculate_optimal_exposure_time(
        sky_rate, inst.camera.dark_current_rate, inst.camera.readout_noise,
        background_dominance_factor=opt.background_dominance_factor
    ))

    target_elevation = 90.0 - float(z_target)
    if target_elevation <= 0.0:
        warnings.append(
            f"Target is below the horizon (elevation {target_elevation:.1f}°): "
            "it cannot be observed at this time, whatever the SNR says."
        )
    elif airmass > 2.0:
        warnings.append("Airmass > 2.0: Extinction model accuracy may degrade.")
    warnings.extend(sun_warnings(sun_elevation))

    return schema.ObservationResponse(
        core=schema.CoreResult(
            total_snr=total_snr,
            single_snr=single_snr,
            required_exposures=final_req_exposures,
            snr_ceiling=snr_ceiling_out,
            target_reachable=target_reachable,
            saturation_time_limit=t_sat,
            optimal_exposure_time=t_opt,
            background_dominance_factor=opt.background_dominance_factor,
            total_exp_time=total_exp_time
        ),
        budget=schema.SignalNoiseBudget(
            source_count_rate=source_rate,
            sky_count_rate=sky_rate,
            peak_pixel_rate=peak_rate
        ),
        diagnostics=schema.PhysicalDiagnostics(
            total_fwhm=total_fwhm,
            effective_area=eff_area,
            pixel_scale=pixel_scale,
            total_throughput=total_throughput,
            enclosed_flux_fraction=f_enc,
            num_pixels_aperture=n_pix,
            num_pixels_sky_estimate=n_est,
            airmass=airmass,
            sky_surface_brightness=float(mu_sky),
            saturation_level=saturation_level,
            scintillation_fraction=scint
        ),
        flags=schema.SystemFlags(
            is_saturated=bool(opt.single_exp_time > t_sat),
            warnings=warnings
        ),
        noise=schema.NoiseBudget(
            single=_noise_components(single_noise, opt.single_exp_time, 1),
            total=None if total_noise is None else _noise_components(total_noise, total_exp_time, num_exposures)
        ),
        # The raw zenith angles, not z_target_safe: a target below the horizon must
        # read as a negative elevation, which the clamped airmass cannot show.
        ephemeris=schema.ObservationEphemeris(
            target_elevation_deg=90.0 - float(z_target),
            moon_elevation_deg=90.0 - float(z_moon),
            moon_phase_angle_deg=float(alpha),
            moon_separation_deg=float(rho),
            sun_elevation_deg=sun_elevation
        )
    )
