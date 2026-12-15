"""Where each number in presets.json came from.

The file was written before anything could check it, and when the checks arrived
every value that had one turned out wrong — four filters that were placeholders,
a throughput 2.6x high, a telescope carrying its neighbour's focal ratio, a
camera with the wrong sensor's pixels. That is not what a partly-sourced file
looks like. It is what an invented one looks like, and the right prior for
anything still unaccounted for is that it was invented too.

So every value is listed here with its origin, and `test_provenance.py` fails if
the file holds a number this table does not, or holds a different number than
the one recorded. Changing a preset now means saying where the new value came
from. Values marked GUESS are not defects to be hidden — they are the honest
state of the file, and the point of naming them is that nobody has to rediscover
which ones they are.

This file is the record and nothing else. The rule it is held to — walking a
preset file, and what a table must say about it — is `castorCLI.provenance`, so
that a host with a preset file of its own can hold it to the same rule. Run as a
script, this file prints the record as the JSON table `castor check` takes:

    uv run python validation/provenance.py > provenance.json
    uv run castor check --presets-file src/castorGUI/data/presets.json --provenance provenance.json

The record covers the shipped file alone, so the command names it. Left to the
search path, `check` would also read the files on CASTOR_PRESETS_PATH and hold
their numbers to this record, which says nothing about them.

Sources, strongest first:

    MEASURED   derived from the observatory's own frames in this suite
    DOCUMENT   a manufacturer datasheet or the observatory's published pages
    DERIVED    computed from a MEASURED or DOCUMENT value
    GUESS      no source. Believe nothing about it.
"""
import json
import sys

from castorCLI import provenance as _rule
from castorCLI.provenance import DERIVED, DOCUMENT, GUESS, MEASURED, walk  # noqa: F401

#: path -> (value, source, note)
PROVENANCE = {
    # ---- Lulin, the site ----------------------------------------------------
    "lulin.environment.location.latitude_deg": (23.47, DOCUMENT, "site pages give 23.469447; frame SITELAT 23.4686"),
    "lulin.environment.location.longitude_deg": (120.87, DOCUMENT, "site pages give 120.872624; frame SITELONG 120.8736"),
    "lulin.environment.location.elevation_m": (2862.0, DOCUMENT, "site pages and frame SITEELEV agree"),
    "lulin.environment.mu_dark": (21.5, GUESS, "fallback only; all five Sloan bands now carry their own (g'r'i' from LOT, u'z' from SLT + DZ936)"),
    "lulin.environment.extinction_coeff": (0.17, GUESS, "fallback only; three sources disagree (QUESTIONS.md 4), and every Sloan band now carries its own from the 2026-11-10 SLT night — slt_dz936.py"),
    "lulin.median_seeing_fwhm": (1.4, GUESS, "no source, but 123 frames give a median FWHM of 1.34\""),

    # ---- Lulin, LOT ---------------------------------------------------------
    "lulin.telescopes.LOT.primary_mirror_diameter": (1.02, DOCUMENT, "Trebur offer, optical specified >1020 mm; 1030 outside. \"1 m\" is the name"),
    "lulin.telescopes.LOT.secondary_mirror_diameter": (0.36, DOCUMENT, "Trebur offer, outside 360 mm; the whole disc obstructs, not the figured 350"),
    "lulin.telescopes.LOT.focal_length": (8.054, DERIVED, "reproduces the 0.3841\"/pix the frames solve"),
    "lulin.telescopes.LOT.optical_throughput": (0.381, MEASURED, "geometric mean; every Sloan band now carries its own, so this is the fallback for a filter added without one"),

    # ---- Lulin, SLT ---------------------------------------------------------
    "lulin.telescopes.SLT.primary_mirror_diameter": (0.406, DOCUMENT, "site pages, 16 inch"),
    "lulin.telescopes.SLT.secondary_mirror_diameter": (0.12, GUESS, "not published"),
    "lulin.telescopes.SLT.focal_length": (3.523, MEASURED, "frame FOCALLEN 3522.8 mm; plate solutions agree on both cameras: DZ936 0.790\"/pix at 13.5 um (3.525 m), DU934P 0.76\"/pix at 13 um (3.528 m). The 3.414 it replaces was f/8.4 x 0.406 m from the site pages, 3% short — slt_dz936.py"),
    "lulin.telescopes.SLT.optical_throughput": (0.349, MEASURED, "geometric mean of the SLT bands below; QUESTIONS.md 5 and 19"),

    # ---- Lulin, SOPHIA (e2v CCD230-42) --------------------------------------
    "lulin.cameras.Sophia.pixel_pitch": (15.0, DOCUMENT, "datasheet and frame XPIXSZ"),
    "lulin.cameras.Sophia.quantum_efficiency": (0.85, GUESS, "datasheet curve gives 90/96/87% at g'r'i'; harmless where the band throughput is measured, wrong 3x in z'; QUESTIONS.md 13"),
    "lulin.cameras.Sophia.dark_current_rate": (0.001, DERIVED, "datasheet 0.00025 at -90C, halving-interval scaled to -80C (4.5-5.9C/halving, same method used for ASI2600MC); consistent with 20 real -80C dark frames, whose frame-to-frame variance came in below read-noise-squared (upper limit, not a detection) — QUESTIONS.md 6"),
    "lulin.cameras.Sophia.readout_noise": (7.9, MEASURED, "photon transfer curve over 123 frames; datasheet -152 1 MHz port says 8.5"),
    "lulin.cameras.Sophia.full_well_capacity": (150000, DOCUMENT, "datasheet -152, single pixel typical; 100000 was the 13.5 um -132 column"),
    "lulin.cameras.Sophia.readout_saturation_level": (60292, MEASURED, "16-bit ADC: 65535 ADU x 0.92 e-/ADU; 15 stars on the end-to-end frames clip there (endtoend.py). Bias offset not subtracted"),

    # ---- Lulin, Andor iKon-M DU934P-BEX2-DD ---------------------------------
    "lulin.cameras.SLT_DU934P.pixel_pitch": (13.0, DOCUMENT, "datasheet and the SLT page, 13 x 13 um"),
    "lulin.cameras.SLT_DU934P.quantum_efficiency": (0.85, GUESS, "no curve read for this sensor"),
    "lulin.cameras.SLT_DU934P.dark_current_rate": (0.017, DOCUMENT, "datasheet BEX2-DD at -80 C; operating temperature assumed"),
    "lulin.cameras.SLT_DU934P.readout_noise": (9.3, MEASURED, "datasheet's 3.3 assumed the 0.05 MHz port; the delivered calibrated frames carry ~9.3, measured twice independently on the NGC 3621 stack (8.9 differencing unregistered frames, 9.3 from the half-stack difference) — validation/data/raw/_extended_2026-09-02/RESULT.md"),
    "lulin.cameras.SLT_DU934P.full_well_capacity": (130000, DOCUMENT, "datasheet, BEX2-DD"),
    "lulin.cameras.SLT_DU934P.readout_saturation_level": (71302, DERIVED, "16-bit ADC x the 1.088 e-/ADU most 2026 frames were calibrated with; frames at gain 2 clip past the 130000 e- well instead"),
    "lulin.cameras.SLT_DU934P.background_flatness_fraction": (0.02, MEASURED, "NGC 3621 stack, SLT r' 2024-04-12, six aperture radii fit sigma^2 = N_pix*(sky+RN^2) + (f*N_pix)^2 with f = 2.0% of the per-frame background; the night was cloudy, so this is an upper limit, not a floor a clear night would also hit — validation/data/raw/_extended_2026-09-02/RESULT.md"),

    # ---- Lulin, SLT's two retired cameras (great-nas archive, 2021-2022) ----
    # SLT's raw nightly archive (Lulin_Observation_data/SLT) spans three
    # cameras on the same telescope: Andor DZ936 (2021-04 to 2022-03), then
    # Apogee Alta U9000 (2022-06 onward, labelled "U42" in some headers until
    # 2022-10 — see below), then the Andor DU934P-BEX2-DD (SLT_DU934P,
    # 2023-06 on). Recorded so historical frames from those eras can be
    # reduced. The DZ936 came back in 2026: Calibrated_Science has it from
    # 2026-03-17 to 2026-11-16 beside the DU934P (2026-07-12 to 2026-11-02),
    # and it is the camera on the telescope now (QUESTIONS.md 19). Its read
    # noise is measured on its own frames (slt_dz936.py).
    "lulin.cameras.SLT_DZ936.pixel_pitch": (13.5, DOCUMENT, "frame headers (DETECTOR=E2V CCD42-40) match Andor's iKon-L 936 datasheet exactly"),
    "lulin.cameras.SLT_DZ936.quantum_efficiency": (0.90, DOCUMENT, "Andor iKon series brochure, iKon-L QE curve, BV sensor peak ~500-700nm; assumed BV not BEX2-DD - no deep-depletion suffix in the header's camera name, unlike the SLT_DU934P's DU934P-BEX2-DD"),
    "lulin.cameras.SLT_DZ936.dark_current_rate": (0.00013, DOCUMENT, "Andor iKon series brochure, iKon-L 936 BV sensor at -80C, matching frame headers' CCD-TEMP"),
    "lulin.cameras.SLT_DZ936.readout_saturation_level": (62258, MEASURED, "2026 frame headers: SATURATE = 62258.2 = 65535 ADU x 0.95 e-/ADU"),
    "lulin.cameras.SLT_DZ936.readout_noise": (5.92, MEASURED, "frame RMSNOISE header, 2026-11 frames; the u' 150 s frames' own sky noise (6 e-/pix of sky) implies 5.7 — slt_dz936.py. Andor's brochure figure, 7.0, assumed a 1 MHz readout the headers never stated"),
    "lulin.cameras.SLT_DZ936.full_well_capacity": (100000, DOCUMENT, "Andor iKon series brochure, iKon-L 936 BV sensor"),
    "lulin.cameras.SLT_U9000.pixel_pitch": (12.0, DOCUMENT, "Lulin's own hosted datasheet (lulin.ncu.edu.tw/.../U9000.pdf) and frame headers agree"),
    "lulin.cameras.SLT_U9000.quantum_efficiency": (0.64, DOCUMENT, "Lulin's own hosted datasheet, peak QE at 550nm"),
    "lulin.cameras.SLT_U9000.dark_current_rate": (0.6, DOCUMENT, "Lulin's own hosted datasheet, quoted at -25C; frame headers show the camera actually ran warmer (~-15C), so the true value is somewhat higher than this, unquantified"),
    "lulin.cameras.SLT_U9000.readout_noise": (12.0, DOCUMENT, "Lulin's own hosted datasheet, system noise at 1MHz"),
    "lulin.cameras.SLT_U9000.full_well_capacity": (110000, DOCUMENT, "Lulin's own hosted datasheet, linear full well typical"),

    # ---- Lulin filters: Astrodon Gen2 curves published by the observatory ----
    "lulin.filters.Sloan_g.central_wavelength": (475.9, DOCUMENT, "transmission-weighted centroid of the measured curve"),
    "lulin.filters.Sloan_g.filter_bandwidth": (147.0, DOCUMENT, "FWHM of the measured curve"),
    "lulin.filters.Sloan_g.filter_transmission": (0.996, DOCUMENT, "peak of the measured curve"),
    "lulin.filters.Sloan_r.central_wavelength": (627.8, DOCUMENT, "measured curve"),
    "lulin.filters.Sloan_r.filter_bandwidth": (131.0, DOCUMENT, "measured curve"),
    "lulin.filters.Sloan_r.filter_transmission": (0.995, DOCUMENT, "measured curve"),
    "lulin.filters.Sloan_i.central_wavelength": (767.6, DOCUMENT, "measured curve"),
    "lulin.filters.Sloan_i.filter_bandwidth": (145.0, DOCUMENT, "measured curve"),
    "lulin.filters.Sloan_i.filter_transmission": (1.0, DOCUMENT, "measured curve peaks at 1.002, clamped"),
    "lulin.filters.Sloan_z.central_wavelength": (962.1, DOCUMENT, "measured curve"),
    "lulin.filters.Sloan_z.filter_bandwidth": (278.0, DOCUMENT, "measured curve, truncated at 1100 nm"),
    "lulin.filters.Sloan_z.filter_transmission": (0.998, DOCUMENT, "measured curve"),
    "lulin.filters.Sloan_u.central_wavelength": (353.4, DOCUMENT, "SLT's Astrodon 2018 u'; LOT's up_Astrondon_2017 has no published curve"),
    "lulin.filters.Sloan_u.filter_bandwidth": (64.8, DOCUMENT, "equivalent width of the same curve; the 56.0 placeholder was 14% narrow"),
    "lulin.filters.Sloan_u.filter_transmission": (1.0, DOCUMENT, "peak of the same curve; 0.9 was the placeholder all five once carried"),

    # ---- Lulin per-band values, from the photometry -------------------------
    "lulin.filters.Sloan_g.environment.mu_dark": (21.79, DERIVED, "21.44 measured (7 nights, ecliptic +16/galactic +21) minus zodiacal_share via skycalc.AT_LULIN"),
    "lulin.filters.Sloan_r.environment.mu_dark": (21.26, DERIVED, "20.92 measured (12 nights, ecliptic +16/galactic +21) minus zodiacal_share via skycalc.AT_LULIN"),
    "lulin.filters.Sloan_i.environment.mu_dark": (20.20, DERIVED, "20.04 measured (7 nights, ecliptic +16/galactic +21) minus zodiacal_share via skycalc.AT_LULIN"),
    "lulin.filters.Sloan_u.environment.mu_dark": (22.73, MEASURED, "SLT + DZ936, 2026-11-10, moon down, astronomical night, X < 1.6, 35 frames; ecliptic -19/galactic -48. Total sky, not split: no zodiacal_share, SkyMapper u zero point with no colour term — slt_dz936.py"),
    "lulin.filters.Sloan_z.environment.mu_dark": (18.71, MEASURED, "SLT + DZ936, 2026-11-10, moon down, astronomical night, X < 1.6, 13 frames; ecliptic -19/galactic -48. Total sky, not split: no zodiacal_share. Replaces the site-wide 21.5 fallback, 2.8 mag too dark — slt_dz936.py"),
    "lulin.filters.Sloan_g.environment.zodiacal_share": (0.274, DERIVED, "skycalc.AT_LULIN, SkyCalc's Paranal zodiacal+starlight share rescaled to Lulin's measured total"),
    "lulin.filters.Sloan_r.environment.zodiacal_share": (0.267, DERIVED, "skycalc.AT_LULIN, SkyCalc's Paranal zodiacal+starlight share rescaled to Lulin's measured total"),
    "lulin.filters.Sloan_i.environment.zodiacal_share": (0.137, DERIVED, "skycalc.AT_LULIN, SkyCalc's Paranal zodiacal+starlight share rescaled to Lulin's measured total"),
    "lulin.filters.Sloan_u.environment.extinction_coeff": (0.44, MEASURED, "SLT + DZ936, 2026-11-10, ZP-airmass fit over X 1.11-2.94, rising 0.38 / setting 0.43, rms 0.024; one night — slt_dz936.py"),
    "lulin.filters.Sloan_g.environment.extinction_coeff": (0.16, MEASURED, "SLT + DZ936, 2026-11-10, X 1.11-2.49, rising 0.162 / setting 0.153, rms 0.007; one night — slt_dz936.py"),
    "lulin.filters.Sloan_r.environment.extinction_coeff": (0.07, MEASURED, "SLT + DZ936, 2026-11-10, X 1.11-2.55, rising 0.062 / setting 0.073, rms 0.005; one night — slt_dz936.py"),
    "lulin.filters.Sloan_i.environment.extinction_coeff": (0.04, MEASURED, "SLT + DZ936, 2026-11-10, X 1.11-2.62, rising 0.093 / setting 0.042, rms 0.013; branches disagree most here — slt_dz936.py"),
    "lulin.filters.Sloan_z.environment.extinction_coeff": (0.05, MEASURED, "SLT + DZ936, 2026-11-10, X 1.11-2.69, rising 0.082 / setting 0.052, rms 0.014; one night — slt_dz936.py"),
    "lulin.filters.Sloan_g.telescope.LOT.optical_throughput": (0.35, MEASURED, "LOT + Sophia, 106 nights / 562 frames, +0.121 mag over 0.313 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_r.telescope.LOT.optical_throughput": (0.543, MEASURED, "LOT + Sophia, 133 nights / 1054 frames, -0.048 mag under 0.568 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_i.telescope.LOT.optical_throughput": (0.308, MEASURED, "LOT + Sophia, 53 nights / 193 frames, -0.014 mag under 0.312 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_u.telescope.LOT.optical_throughput": (0.043, MEASURED, "reduce_lot_calibrated.py up, 5 calibrated 300 s frames 2026-10-10/11, X 1.22-1.50, Gaia GSPC u_sdss, corrected 2.5 -> 6 FWHM (0.91); SkyMapper u agrees. Above the atmosphere with SLT's k 0.44, not LOT's own; T_sys 0.037"),
    "lulin.filters.Sloan_z.telescope.LOT.optical_throughput": (0.077, MEASURED, "LOT + Sophia, 43 nights / 196 frames, +0.026 mag over 0.075 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),

    # ---- Lulin, SLT throughput and extinction (2024-04-14, SN2024ggi) --------
    # A single photometric night with a real airmass sweep (1.81-3.72), the
    # first LOT/SLT data ever to have one — see QUESTIONS.md 4. Calibrated
    # against SkyMapper DR4 (Pan-STARRS DR2 does not cover this field's
    # declination, -32.8 deg), so carries an extra, undated systematic on top
    # of the photometric fit error quoted: SkyMapper's natural u/v/g/r/i/z
    # system is close to but not identical to Sloan/SDSS, and no colour-term
    # transform between the two has been applied. iterative sigma-clipped fit
    # of ZP vs airmass across the night (~1 hour of the night was cloud-
    # affected and rejected — see the -1.17 mag single-frame outlier this
    # caught). optical_throughput here is implied_optical_train = T_sys /
    # (QE * filter_transmission), same convention as LOT's rows above.
    "lulin.filters.Sloan_u.telescope.SLT.optical_throughput": (0.39, MEASURED, "0.205 (slt.py, 2024-04-14, DU934P) x 1.9: SLT + DZ936 u' zero points from Kinder AutoPhOT calibration stars (Gaia XP u, 2 frames, +0.72 mag), transient zero points (+0.67) and star S/N (1.3x) all said 0.7 mag low; the sky on both cameras agrees once moved here, not into a QE — QUESTIONS.md 21"),
    "lulin.filters.Sloan_g.telescope.SLT.optical_throughput": (0.435, MEASURED, "SLT + DZ936 (its camera now), 93 nights / 2359 frames, +0.081 mag over 0.404 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_r.telescope.SLT.optical_throughput": (0.558, MEASURED, "SLT + DZ936, 101 nights / 1277 frames, -0.014 mag under 0.565 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_i.telescope.SLT.optical_throughput": (0.424, MEASURED, "SLT + DZ936, 93 nights / 608 frames, -0.035 mag under 0.438 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_z.telescope.SLT.optical_throughput": (0.217, MEASURED, "SLT + DZ936, 88 nights / 335 frames, -0.157 mag under 0.251 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_z.telescope.SLT_DU934P.optical_throughput": (0.316, MEASURED, "SLT + DU934P, 77 nights / 198 frames of 2025-09..2026-09, +0.249 mag over 0.251 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_i.telescope.SLT_DU934P.optical_throughput": (0.522, MEASURED, "SLT + DU934P, 82 nights / 374 frames of 2025-09..2026-09, +0.191 mag over 0.438; deep-depletion red response beyond its datasheet QE — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_r.telescope.SLT_DU934P.optical_throughput": (0.611, MEASURED, "SLT + DU934P, 93 nights / 676 frames of 2025-09..2026-09, +0.085 mag over 0.565 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_g.telescope.SLT_DU934P.optical_throughput": (0.46, MEASURED, "SLT + DU934P, 89 nights / 367 frames of 2025-09..2026-09, +0.141 mag over 0.404; past the 0.05 mag camera tolerance. DU934P rose ~0.1 mag/yr 2024-26 — validation/lulin_recent.py zp (PS1 12-19 mag, 3-FWHM aperture, per-frame S/N>30) on 24,371 Lulin frames 2024-03..2026-12 and fit --zp: median of nightly median (measured - CASTOR typical-night ZP) over the camera's last 12 months; gain-2.0 frames dropped, DZ936 frames labelled 1.088 e-/ADU read as 0.95; per camera, last 12 months chosen on time-ordered 70/30 and 60/40 night splits (QUESTIONS.md 24)"),

    # ---- SLT cameras, QE per band ------------------------------------------
    # Read off Andor's published QE curves (iKon-L 936 'BV' for the DZ936, iKon-M 934 'BEX2-DD' for the DU934P;
    # the same curves in Lulin's own copy of the 934 sheet), averaged over each Sloan band; about +/-0.03.
    # Each camera's flat quantum_efficiency stays as the fallback for bands with no entry.
    "lulin.filters.Sloan_u.camera.SLT_DZ936.quantum_efficiency": (0.19, DOCUMENT, "Andor iKon-L 936 specifications, BV curve averaged over Sloan u'"),
    "lulin.filters.Sloan_u.camera.SLT_DU934P.quantum_efficiency": (0.42, DOCUMENT, "Andor iKon-M 934 specifications (and Lulin's copy), BEX2-DD curve averaged over Sloan u'"),
    "lulin.filters.Sloan_g.camera.SLT_DZ936.quantum_efficiency": (0.87, DOCUMENT, "Andor iKon-L 936 specifications, BV curve averaged over Sloan g'"),
    "lulin.filters.Sloan_g.camera.SLT_DU934P.quantum_efficiency": (0.9, DOCUMENT, "Andor iKon-M 934 specifications (and Lulin's copy), BEX2-DD curve averaged over Sloan g'"),
    "lulin.filters.Sloan_r.camera.SLT_DZ936.quantum_efficiency": (0.95, DOCUMENT, "Andor iKon-L 936 specifications, BV curve averaged over Sloan r'"),
    "lulin.filters.Sloan_r.camera.SLT_DU934P.quantum_efficiency": (0.91, DOCUMENT, "Andor iKon-M 934 specifications (and Lulin's copy), BEX2-DD curve averaged over Sloan r'"),
    "lulin.filters.Sloan_i.camera.SLT_DZ936.quantum_efficiency": (0.82, DOCUMENT, "Andor iKon-L 936 specifications, BV curve averaged over Sloan i'"),
    "lulin.filters.Sloan_i.camera.SLT_DU934P.quantum_efficiency": (0.935, DOCUMENT, "Andor iKon-M 934 specifications (and Lulin's copy), BEX2-DD curve averaged over Sloan i'"),
    "lulin.filters.Sloan_z.camera.SLT_DZ936.quantum_efficiency": (0.33, DOCUMENT, "Andor iKon-L 936 specifications, BV curve averaged over Sloan z'"),
    "lulin.filters.Sloan_z.camera.SLT_DU934P.quantum_efficiency": (0.5, DOCUMENT, "Andor iKon-M 934 specifications (and Lulin's copy), BEX2-DD curve averaged over Sloan z'"),

    # ---- VLT / FORS2 --------------------------------------------------------
    # Never the default, and nobody here observes with it. It did lack a site
    # entirely until a user asked why: unlike the amateur rigs, Paranal's
    # location is exactly known, so leaving it unset was an oversight rather
    # than the deliberate choice that omission is for genuinely portable gear.
    "vlt.environment.location.latitude_deg": (-24.6275, DOCUMENT, "ESO/Wikidata, 24d37'38\"S"),
    "vlt.environment.location.longitude_deg": (-70.4042, DOCUMENT, "ESO/Wikidata, 70d24'17\"W"),
    "vlt.environment.location.elevation_m": (2635.0, DOCUMENT, "ESO's published Paranal elevation"),
    "vlt.environment.mu_dark": (21.61, DOCUMENT, "ESO Paranal astroclimate page, Table 1: zenith-corrected V-band mean, FORS1, 3900 images over 174 nights Apr 2000-Sep 2001, rms 0.20"),
    "vlt.environment.extinction_coeff": (0.135, DERIVED, "Patat et al. 2011 (A&A 527, A91) spectral extinction curve, integrated against the measured V_HIGH+114 curve in data/fors2_v_high_114.dat; plain 5500A value is 0.131"),
    "vlt.telescopes.VLT.primary_mirror_diameter": (8.0, GUESS, "a VLT unit telescope is 8.2 m"),
    "vlt.telescopes.VLT.secondary_mirror_diameter": (1.088, GUESS, "no source found"),
    "vlt.telescopes.VLT.focal_length": (24.75, GUESS, "no source found"),
    "vlt.telescopes.VLT.optical_throughput": (0.771, GUESS, "ESO's rates imply about 0.36 for optics and detector together"),
    "vlt.cameras.FORS2_MIT.pixel_pitch": (15.0, GUESS, "plausible for the MIT CCD, not verified"),
    "vlt.cameras.FORS2_MIT.quantum_efficiency": (0.781, GUESS, "no source found"),
    "vlt.cameras.FORS2_MIT.dark_current_rate": (0.000583, DOCUMENT, "appears verbatim in ESO's ETC output"),
    "vlt.cameras.FORS2_MIT.readout_noise": (3.15, DOCUMENT, "appears verbatim in ESO's ETC output"),
    "vlt.cameras.FORS2_MIT.full_well_capacity": (80400, DOCUMENT, "appears verbatim in ESO's ETC output"),
    "vlt.filters.FORS2_g_HIGH.central_wavelength": (467.0, GUESS, "no source found"),
    "vlt.filters.FORS2_g_HIGH.filter_bandwidth": (160.3, GUESS, "no source found"),
    "vlt.filters.FORS2_g_HIGH.filter_transmission": (0.85, GUESS, "over-predicts ESO by 148%"),
    "vlt.filters.V_HIGH+114.central_wavelength": (550.0, GUESS, "measured curve centroid is 549.2"),
    "vlt.filters.V_HIGH+114.filter_bandwidth": (114.0, GUESS, "matches the filter's name; curve FWHM agrees"),
    "vlt.filters.V_HIGH+114.filter_transmission": (0.51, GUESS, "measured curve peaks at 0.897; the 0.51 absorbs an optical throughput twice too high"),

    # ---- Other, the user's own amateur rig ----------------------------------
    # Nominally sited at Hehuan Mountain's Yuanfeng viewpoint, an IDA-certified
    # dark-sky park entrance, but the gear travels — this is a starting point,
    # not a claim about where any given exposure was actually taken.
    "other.environment.location.latitude_deg": (24.1144, DOCUMENT, "darksky.tw park boundary map, Yuanfeng (south) anchor"),
    "other.environment.location.longitude_deg": (121.2220, DOCUMENT, "darksky.tw park boundary map, Yuanfeng (south) anchor"),
    "other.environment.location.elevation_m": (2756.0, DOCUMENT, "Yuanfeng checkpoint, Taiwan Highway 14A km 24.3"),
    "other.environment.mu_dark": (21.1, GUESS, "SQM reading reported at Yuanfeng by Taiwan's dark-sky monitoring group; park average is quoted 21.3-21.7. SQM is not exactly Johnson V"),
    "other.environment.extinction_coeff": (0.17, DERIVED, "borrowed from Lulin's own site value; Yuanfeng is 2756 m against Lulin's 2862 m, both Taiwan high-mountain sites"),

    "other.telescopes.RedCat51.primary_mirror_diameter": (0.051, DOCUMENT, "William Optics spec"),
    "other.telescopes.RedCat51.secondary_mirror_diameter": (0.0, DOCUMENT, "refractor; no central obstruction"),
    "other.telescopes.RedCat51.focal_length": (0.250, DOCUMENT, "William Optics spec, f/4.9"),
    "other.telescopes.RedCat51.optical_throughput": (0.9, GUESS, "no photometric measurement; a plausible multi-coated apo figure, not validated end to end"),
    "other.telescopes.RedCat71.primary_mirror_diameter": (0.071, DOCUMENT, "William Optics spec"),
    "other.telescopes.RedCat71.secondary_mirror_diameter": (0.0, DOCUMENT, "refractor; no central obstruction"),
    "other.telescopes.RedCat71.focal_length": (0.350, DOCUMENT, "William Optics spec, f/4.9"),
    "other.telescopes.RedCat71.optical_throughput": (0.9, GUESS, "no photometric measurement; a plausible multi-coated apo figure, not validated end to end"),
    "other.telescopes.FLT91.primary_mirror_diameter": (0.091, DOCUMENT, "William Optics spec (Fluorostar 91)"),
    "other.telescopes.FLT91.secondary_mirror_diameter": (0.0, DOCUMENT, "refractor; no central obstruction"),
    "other.telescopes.FLT91.focal_length": (0.540, DOCUMENT, "William Optics spec, f/5.9"),
    "other.telescopes.FLT91.optical_throughput": (0.9, GUESS, "no photometric measurement; a plausible multi-coated apo figure, not validated end to end"),
    "other.telescopes.ZS73III.primary_mirror_diameter": (0.073, DOCUMENT, "William Optics spec"),
    "other.telescopes.ZS73III.secondary_mirror_diameter": (0.0, DOCUMENT, "refractor; no central obstruction"),
    "other.telescopes.ZS73III.focal_length": (0.430, DOCUMENT, "William Optics spec, f/5.9"),
    "other.telescopes.ZS73III.optical_throughput": (0.9, GUESS, "no photometric measurement; a plausible multi-coated apo figure, not validated end to end"),
    "other.telescopes.FSQ106.primary_mirror_diameter": (0.106, DOCUMENT, "Takahashi spec (FSQ-106EDX4)"),
    "other.telescopes.FSQ106.secondary_mirror_diameter": (0.0, DOCUMENT, "refractor; no central obstruction"),
    "other.telescopes.FSQ106.focal_length": (0.530, DOCUMENT, "Takahashi spec, f/5.0"),
    "other.telescopes.FSQ106.optical_throughput": (0.9, GUESS, "no photometric measurement; a plausible multi-coated apo figure, not validated end to end"),

    "other.cameras.ASI2600MC.pixel_pitch": (3.76, DOCUMENT, "ZWO spec, Sony IMX571"),
    "other.cameras.ASI2600MC.quantum_efficiency": (0.80, DOCUMENT, "ZWO spec, peak QE"),
    "other.cameras.ASI2600MC.dark_current_rate": (0.000514, DERIVED, "interpolated between ZWO's own published 0.0022 e-/s at 0C and 0.00012 e-/s at -20C to a -10C operating point, assuming the halving-per-degree scaling this suite used for SOPHIA"),
    "other.cameras.ASI2600MC.readout_noise": (1.51, DOCUMENT, "community-measured at gain 100 (HCG mode); ZWO's headline 1.0e is a different, higher gain"),
    "other.cameras.ASI2600MC.full_well_capacity": (16760, DOCUMENT, "community-measured at gain 100; ZWO's headline 73ke is gain 0"),
    "other.cameras.ASI533MC.pixel_pitch": (3.76, DOCUMENT, "ZWO spec, Sony IMX533"),
    "other.cameras.ASI533MC.quantum_efficiency": (0.80, DOCUMENT, "ZWO spec, peak QE"),
    "other.cameras.ASI533MC.dark_current_rate": (0.000514, GUESS, "no ASI533-specific figure found; borrowed the ASI2600's own -10C interpolation as a same-generation Sony back-illuminated sensor proxy"),
    "other.cameras.ASI533MC.readout_noise": (1.5, DOCUMENT, "community-measured at gain 100 (HCG mode); ZWO's headline 1.0e is a different, higher gain"),
    "other.cameras.ASI533MC.full_well_capacity": (16650, DERIVED, "no ASI533-specific figure found; derived from its own commonly-cited ~13.4 stop dynamic range at gain 100 times its 1.5e read noise, which lands within 1% of the ASI2600's own directly-measured gain-100 full well"),
    # ---- Lulin sky and moon, refit from recent frames (QUESTIONS.md 21) ----
    "lulin.filters.Sloan_u.environment.moon_extinction_coeff": (0.17, DOCUMENT, "Krisciunas & Schaefer 1991 fitted their moonlight with the V extinction (0.172 at Mauna Kea); the band's own k cut red moonlight by k_band/k_V — QUESTIONS.md 21"),
    "lulin.filters.Sloan_u.environment.moon_scale": (0.5, MEASURED, "moonlit frames over published KS91, median residual zero, LOT and SLT pooled — validation/lulin_recent.py fit, 1718 calibrated frames 2025-01..2026-11 (QUESTIONS.md 21)"),
    "lulin.filters.Sloan_g.environment.moon_extinction_coeff": (0.17, DOCUMENT, "Krisciunas & Schaefer 1991 fitted their moonlight with the V extinction (0.172 at Mauna Kea); the band's own k cut red moonlight by k_band/k_V — QUESTIONS.md 21"),
    "lulin.filters.Sloan_g.environment.moon_scale": (1.2, MEASURED, "moonlit frames over published KS91, median residual zero, LOT and SLT pooled — validation/lulin_recent.py fit, 1718 calibrated frames 2025-01..2026-11 (QUESTIONS.md 21)"),
    "lulin.filters.Sloan_r.environment.moon_extinction_coeff": (0.17, DOCUMENT, "Krisciunas & Schaefer 1991 fitted their moonlight with the V extinction (0.172 at Mauna Kea); the band's own k cut red moonlight by k_band/k_V — QUESTIONS.md 21"),
    "lulin.filters.Sloan_r.environment.moon_scale": (0.84, MEASURED, "moonlit frames over published KS91, median residual zero, LOT and SLT pooled — validation/lulin_recent.py fit, 1718 calibrated frames 2025-01..2026-11 (QUESTIONS.md 21)"),
    "lulin.filters.Sloan_i.environment.moon_extinction_coeff": (0.17, DOCUMENT, "Krisciunas & Schaefer 1991 fitted their moonlight with the V extinction (0.172 at Mauna Kea); the band's own k cut red moonlight by k_band/k_V — QUESTIONS.md 21"),
    "lulin.filters.Sloan_i.environment.moon_scale": (0.8, MEASURED, "moonlit frames over published KS91, median residual zero, LOT and SLT pooled — validation/lulin_recent.py fit, 1718 calibrated frames 2025-01..2026-11 (QUESTIONS.md 21)"),
    "lulin.filters.Sloan_z.environment.moon_extinction_coeff": (0.17, DOCUMENT, "Krisciunas & Schaefer 1991 fitted their moonlight with the V extinction (0.172 at Mauna Kea); the band's own k cut red moonlight by k_band/k_V — QUESTIONS.md 21"),
    "lulin.filters.Sloan_z.environment.moon_scale": (0.89, MEASURED, "moonlit frames over published KS91, median residual zero, LOT and SLT pooled — validation/lulin_recent.py fit, 1718 calibrated frames 2025-01..2026-11 (QUESTIONS.md 21)"),
    # ---- Typical night and seeing (QUESTIONS.md 22) ----
    # ---- Lulin sky, 2026-12: zenith sky per telescope and camera, horizon brightening (QUESTIONS.md 23)
    "lulin.environment.van_rhijn_share": (1.0, DOCUMENT, "Krisciunas & Schaefer 1991 (PASP 103, 1033) eq. 2 as published, X 10^(-0.4 k (X-1)) with van Rhijn's X; 6,049 Lulin moonless frames brighten 0.6-0.9 mag from airmass 1.05 to 2.25 in g'r'i'z' on all three cameras and all three years, and on time-ordered 70/30 and 60/40 night splits 1.25 beats 1 by under 0.01 mag while 0.5 is 0.02 worse, so the published 1 — QUESTIONS.md 23"),
    "lulin.filters.Sloan_u.sky.SLT.mu_dark": (22.97, MEASURED, "SLT moonless frames, 794 frames; DU934P 23.00 and DZ936 22.96 agree within 0.1 — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_u.sky.LOT.mu_dark": (23.24, MEASURED, "LOT moonless frames, 75 frames — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_g.sky.LOT.mu_dark": (22.09, MEASURED, "LOT moonless frames, 523 frames; the band's 21.79 was 0.3 too bright for LOT once its g' throughput rose 12% — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_r.sky.LOT.mu_dark": (21.17, MEASURED, "LOT moonless frames, 1139 frames — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_i.sky.LOT.mu_dark": (20.41, MEASURED, "LOT moonless frames, 207 frames — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_i.sky.SLT.mu_dark": (20.47, MEASURED, "SLT moonless frames, 1244 frames; DU934P 20.46 and DZ936 20.54 now within 0.1 (the 0.16 they differed by in QUESTIONS.md 23 was DU934P's throughput) — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_z.sky.LOT.mu_dark": (19.26, MEASURED, "LOT moonless frames, 134 frames — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.filters.Sloan_z.sky.SLT.mu_dark": (19.18, MEASURED, "SLT moonless frames, 677 frames; DU934P 19.19 and DZ936 19.17 now agree (the 0.30 of QUESTIONS.md 23 was DU934P's throughput) — validation/lulin_recent.py fit --keep-moon --zp --camera-tolerance 0.15 (a camera sky of its own lost to its telescope's on the time-ordered night splits once the throughput is per camera), after the throughput above (a throughput moves the implied sky by 2.5 log10 of its ratio), on every year of 19,974 frames 2024-04..2026-12 without gain-2.0 frames, zenith sky under van_rhijn_share 1 (QUESTIONS.md 24)"),
    "lulin.environment.transparency": (0.91, MEASURED, "LOT, 4,107 lab-pipeline zero points on 214 nights 2024-09..2026-09: the median night is 0.10 mag below the clearest tenth in g' r' i' z' alike"),
    "lulin.telescopes.LOT.median_fwhm": (1.6, MEASURED, "Kinder AutoPhOT image_fwhm x 0.3841 \"/px, 95 LOT/SOPHIA frames 2026-11..12 (the lab pipeline's SExtractor FWHM reads 2.7 on 4,060 frames: a different definition)"),
    "lulin.telescopes.SLT.median_fwhm": (2.3, MEASURED, "Kinder AutoPhOT image_fwhm x 0.7898 \"/px, 2,309 SLT/DZ936 frames 2026: median 2.26, quartiles 2.01-2.63"),
}


def summary(profiles):
    """How many values in this file have a source, by profile."""
    return _rule.summary(profiles, PROVENANCE)


if __name__ == "__main__":
    json.dump({path: list(record) for path, record in PROVENANCE.items()}, sys.stdout, indent=2)
    sys.stdout.write("\n")
