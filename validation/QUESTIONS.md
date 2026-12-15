# Open questions

Everything CASTOR does not know, in one place, with the same field on every
entry: **who can close it**. That field is the point of the file. Until now the
open items were spread across this document, the standing findings in
[VALIDATION_REPORT.md](VALIDATION_REPORT.md), the `GUESS` rows in `provenance.py`, the strict xfail
reasons and a docstring, and the honest answer to "what is still open?" was that
nobody could say without reading all five.

Everything here concerns Lulin unless it says otherwise. Numbers come from 123
calibrated LOT/SOPHIA frames over 18 nights (2025-09-29 to 2026-02-15), reduced
against Pan-STARRS DR2; method is in `lulin.py`. Where a prototype is cited it
is one of the two Perl calculators CASTOR was refactored from, transcribed in
`lulin_prototype.py`.

## Release handoff — 2026-09-18

Start here after a long break. This is the state of `main` at `8d72093`, before
any official release or version tag. The package still declares version 0.1.0.
The default GitHub workflow runs the specification suite; desktop packages are
built only by manually dispatching that workflow.

**What reached `main` during the September freeze.** The end-to-end test became
reproducible in `validation/` (`a4dd05c`, HAP-69), and a supposed bright-star
noise failure was traced to the 16-bit ADC ceiling rather than the noise model
(same commit, HAP-72). The tight 0.85-FWHM aperture was confirmed to be
sensitive to PSF changes in real reductions; §5.2 of the ATBD now tells a user
with simple aperture photometry to supply the larger aperture they actually
use (`114702c`, HAP-11). The sky-estimate cost, SLT read noise, and correlated
background term were added or corrected (`051994e`, `f393a54`, `6a34861`);
SLT/DU934P now has a measured 2% `background_flatness_fraction` in its preset.
The ATBD aperture statement was corrected (`a4dd05c`, HAP-71). Four SLT
SN2024ggi nights still cannot separate extinction from per-night transparency
(`7365adf`, HAP-73), so the Lulin preset retains its site-wide 0.17 fallback.
The sky-model check exposed an uncharacterised light-pollution component at
Lulin (`5b45ad5`, HAP-10); see questions 9, 10 and 16.

**What has external support.** LOT/SOPHIA r' noise agrees with the observed
per-star scatter on one night and field: median observed/predicted SNR 1.011
for 261 saturation-safe stars below 60 ke-, with bootstrap 95% interval
0.980–1.050. SLT r' extended-source aperture noise agrees to about 1% at
large radii after its read-noise and flatness corrections. These results and
their narrower operating conditions are in `VALIDATION_REPORT.md`; they do not
establish accuracy across all filters, pointings, sky levels or instruments.

**Before an official release.** Question 17 is now fixed: solve-for-time inverts
the full stacked-SNR relation, so a returned frame count actually reaches the
requested SNR, and a request above the flatness ceiling is reported as
unreachable (`target_reachable = false`, `required_exposures = null`) through the
response schema, the CLI and the GUI rather than answered with a wrong count. The
former strict xfail in `test_solve_time_floor.py` is now a passing regression.
What remains is release mechanics: re-run both test suites and the preset check,
exercise a freshly packaged desktop app on each supported platform, choose the
release version, and create release notes and a tag. A passing push workflow
alone has not exercised the packaging jobs.

**Known limits to disclose even after that fix.** The sky model has not been
validated across pointings and lunar conditions (HAP-10); Lulin extinction
remains unmeasured by band (question 4); the default tight aperture needs a
reduction method that controls PSF variation (HAP-11); VLT is explicitly a
demonstration profile (questions 14–15); colour (Bayer) cameras, including
both in the `other` profile, are modelled as monochrome and predict optimistic
SNR (question 18). Other unresolved measurements and
model gaps stay in the table below, with the person or work needed to close
each. Do not treat a green specification suite as evidence that every preset
is empirically calibrated.

**Deliberately deferred.** Spectral SED handling (HAP-76), a free extended
source aperture (HAP-77), a revised target format (HAP-68), moon-state display
(HAP-74), stale-result indication (HAP-75), and the `environment` rename
(HAP-14) are feature work. Structural refactoring is tracked in HAP-100.
Readout overhead is question 11 and HAP-113. Revisit these after the release
correctness gate, with tests around each behavior before changing it.

**Resume commands.** From a clean checkout run `uv sync --locked`,
`uv run pytest`, `uv run pytest validation`, and `uv run castor check`. The
first suite should pass; the validation suite intentionally contains strict
xfails documenting unresolved claims. Read this file, then the report and
`docs/LESSONS.md`, before changing any preset value or interpreting a prior
validation result.

**Who can close it**

| | |
|---|---|
| **ASK** | Only the observatory knows. A conversation closes it. |
| **OBSERVE** | Needs telescope time. Nobody can answer it from a desk. |
| **BUILD** | Ours. No permission required, only work. |
| **DECIDE** | Ours, and the work is small once somebody chooses. |

| # | Question | Who | Held open by |
|---|---|---|---|
| 1 | Why is r' 1.81x g' and i'? | ASK | — |
| 2 | ~~How big is LOT's secondary?~~ | **CLOSED** | answered by Trebur's offer |
| 3 | Were the prototype's efficiencies measured, and on which camera? | ASK | likely unanswerable — 2005, nobody left to ask |
| 4 | What is the extinction in each band? | OBSERVE | still open — four setting nights are degenerate, not just 2024-04-14 |
| 5 | SLT has no photometry at all | OBSERVE | **CLOSED** — SN2024ggi/SLT, 2024-04-14 |
| 6 | SOPHIA's dark current at −80 °C | OBSERVE | **Closed to an upper limit** — see below |
| 7 | LOT's own u' filter is still unmeasured | DECIDE | **CLOSED for throughput** — 0.043, 5 frames 2026-10-10/11 (z' too: 0.075); why so low is open |
| 8 | Sky and throughput are tables where the physics is a curve | BUILD | strict xfail, `test_eso.py` |
| 9 | Zodiacal light is not modelled | BUILD | Partly closed |
| 10 | Galactic background is not modelled | BUILD | Partly closed |
| 11 | Readout overhead is not modelled | BUILD | — |
| 12 | `background_dominance_factor` has no source | DECIDE | Narrowed — schema default, ATBD 4.3.5 |
| 13 | SOPHIA's QE is one flat number | BUILD | `GUESS` row |
| 14 | The VLT profile is mostly invention | DECIDE | 12 `GUESS` rows |
| 15 | FORS2's throughput is a fudge that works in one band | BUILD | strict xfail, `test_eso.py` |
| 16 | Everything measured here looks in one direction | OBSERVE | `test_lulin.py` |
| 17 | Solve-for-time ignores the correlated flatness-noise ceiling | BUILD | Closed — `test_solve_time_floor.py` |
| 18 | Colour (Bayer) cameras are modelled as monochrome | BUILD | caveat on the `other` profile |
| 20 | Older throughputs are aperture fluxes, not total fluxes | BUILD | `lulin.py`, `slt.py`, `slt_dz936.py` |

---

## 1. Why is r' nearly twice as efficient as g' and i'? — ASK

**Measured.** Total system throughput above the atmosphere, from aperture
photometry on 14 photometric nights: g' 0.265, r' 0.480, i' 0.265. Both ratios
are 1.81.

**Ruled out, twice over.** Not the detector: SOPHIA's datasheet QE reads 90%,
96% and 87% at the three band centres, which gives ratios of 1.07 and 1.13. Not
the filters: their transmission curves are published and measured, and the
bandpass arithmetic was checked against a full spectral integration. And now not
the optics either — the 2011 prototype decomposes throughput into
`m1 x m2 x glass x T_peak x QE`, and its optical chain is flat to 2.3% from g'
to i'. On the observatory's own model the telescope cannot do this.

**And there is now a level to compare against, not only a shape.** Trebur's offer
specifies the coating as Al+SiO2 at 90%, so two mirrors should deliver 0.81
before the filter and the detector. Dividing the measured throughputs by the
datasheet QE and the measured filter peaks leaves an implied optical train of
0.296 / 0.503 / 0.304 — **36%, 62% and 38% of the figure the telescope was sold
with.** Some of that gap is real and expected: the offer does not cover the
corrector, SOPHIA's window, or twenty-four years. A factor of 2.7 in g' is a lot
to put down to windows.

**Weakly corroborated.** The 2005 prototype's totals, interpolated onto our band
centres, give 0.37 / 0.47 / 0.32 — the same peak at r', and r' agrees to 3%. But
that total includes an unnamed camera's QE, so the shape may be that detector.
See question 3.

**Not corroborated by the second analysis, despite appearances.** Wang Tong's
reduction of this ratio gives about 1.5, close enough to look like independent
support, but it is the same frames run through an older version of the core;
feeding her inputs to that version reproduces 1.60, so the gap to 1.81 measures
our own change of engine, not the sky. Nothing here is a second observation.

**What changes with an answer.** Nothing about the calculator: the measured
numbers are in `presets.json` and it predicts correctly whichever the cause is.
This matters to the observatory. If it is coating loss, these numbers are the
evidence for a recoating case.

## 2. How big is LOT's secondary? — CLOSED

**360 mm.** Lulin publishes Trebur's 2001 offer document, which states it
outright: secondary 360 mm outside diameter, optical diameter above 350; primary
1030 mm outside, optical above 1020, with a 280 mm hole. It is a *classical*
Cassegrain — parabolic primary, hyperbolic secondary at conic −4.84 — and not the
Ritchey–Chrétien this file assumed while guessing.

**The 130 mm was never a mirror.** `APTAREA = 772125 mm²` matches
π/4 · (1030² − 280²) to 0.08%: whoever configured MaxIm subtracted the hole
through the middle of the primary instead of the shadow the secondary casts on
it. The hole sits behind the secondary and removes no light the secondary has
not already removed, so the header over-states the collecting area by 7.9%.
Reading it against a nominal 1 m aperture is what produced the phantom.

**Nothing downstream moved.** Only the product A_eff × T_sys is constrained by
the frames, so a geometry change normally forces the throughput the other way.
The documented 1020/360 gives 0.7153 m² where the invented 1000/300 gave 0.7147 —
0.09% apart, because two wrong numbers had been cancelling. `presets.json` now
carries the documented pair, `test_lulin.py` asserts all three facts, and the
strict xfail is gone.

## 3. Were the prototype's efficiencies measured, and on which camera? — ASK

**Known.** The 2005 file gives total throughputs of U 0.07 / B 0.27 / V 0.54 /
R 0.46 / I 0.20 and never names its camera. The 2011 rewrite lists three cameras
with per-band QE — PI1300B, SI1100, NCUcam-1 — and none of them is SOPHIA, which
post-dates it. The 2011 file is also an unfinished draft: `XXX` for most dark
currents, blank Sloan QE for one camera, a duplicated hash key.

**Not known, and probably staying that way.** Whether either set of numbers was
measured or estimated — asked 2026-08-24, the answer is 2005, and there is
nobody left to ask who would know. Treat this as unlikely to close on any
useful timescale rather than pending.

**What changes with an answer.** It decides question 1. If they were estimates,
the 2005 agreement at r' is coincidence and our photometry is the only evidence
that exists. If they were measured on a camera whose QE was flat, the shape is
the telescope's and has been for twenty years. Absent an answer, the honest
default is the weaker reading: `lulin_prototype.py`'s comparison stays what
README.md already calls it — "weakly corroborated," not confirmed.

## 4. What is the extinction in each band? — CLOSED for one night

**2026-11-10 delivered it.** SLT + DZ936, AT2026afqt: the field rose from X 1.64
to the meridian (1.107, ~15:45 UTC) and set to 4.9, so airmass stopped tracking
time — the first condition asked for below. The night was photometric and the
check asked for below passes: the rising and setting branches give the same k
to 0.01 in g'r' and 0.05 in u'i'z'.

| | u' | g' | r' | i' | z' |
|---|---|---|---|---|---|
| k, both branches | 0.443 | 0.158 | 0.071 | 0.038 | 0.051 |
| rising only | 0.381 | 0.162 | 0.062 | 0.093 | 0.082 |
| setting only | 0.433 | 0.153 | 0.073 | 0.042 | 0.052 |

Each Sloan filter in `presets.json` now carries its k (rounded to 0.01); 0.17
stays as the site fallback. One night: whether Lulin's extinction moves night to
night is not known, and a second rising-and-setting night is what would say.
`slt_dz936.py`, `test_slt_dz936.py`. What follows is the history of the
attempts that could not.

**Attempted and failed, on a night that had everything except photometric
conditions.** SLT/SN2024ggi, 2024-04-14: 241 frames, five bands, airmass 1.81
to 3.72 in one continuous run. That is precisely the observation this question
had been asking for since it was written, and it still did not deliver.

**Why not, established without any model.** Take frames at the *same* airmass
from early and late in the night. The extinction term between them is identical
by definition, so any difference in zero point is transparency alone. Pairing
the 12:0x-14:2x frames against the 14:50-15:35 ones at matched airmass:

| band | fainter, late vs early, at equal airmass |
|---|---|
| u' | 0.35 mag |
| g' | 0.40 |
| r' | 0.17 |
| i' | 0.11 |
| z' | 0.14 |

An hour of cloud crossed at 14:34 and the sky never fully came back. Because
the target was setting, the second half of the night is also the high-airmass
half — so a transparency decline and an airmass rise move together, and
`zp = zp0 - k*X` cannot tell them apart. It attributes the fade to airmass.

**The inflation matches the fade, band by band**, which is what identifies it as
weather rather than a genuinely dusty site. Against literature for a good site,
the excess is +0.06 (u') / +0.29 (g') / +0.15 (r') / +0.13 (i') / -0.01 (z'):
g' faded most and is inflated most.

Re-fitting the post-cloud ascending branch alone lowers everything without
rescuing it — u' 0.605, g' 0.485, r' 0.258, i' 0.197, z' 0.049, still 2-3x
literature in g'r'i' while u' and z' land near it, which is not a physical
extinction curve since real extinction is smooth in wavelength.

**What the night did establish.** Extinction falls monotonically towards the
red, on every cut of the data. That is more than the LOT 18-night fit could do —
it gets the ordering backwards (see the strict xfail in `test_lulin.py`) — and
it is the one extinction result this project can currently defend.

**Four nights, same wall.** 2024-04-14 is one of four SN2024ggi nights that each
sweep airmass 1.81 to ~3.8 (04-12/13/14/16). All four were re-reduced against
the same SkyMapper references — 862 frames, `reduce_slt_extinction.py` — and
fitted jointly, one extinction shared across nights with a free transparency
term per night (`analyze_slt_extinction.py`). It does not close the question,
and the fit reports why: k correlates with the per-night nuisance terms at up to
**0.98**, i.e. it is not identified. Several bands come out negative (stars
brightening as they set — transparency improving faster than the air dims),
which is unphysical:

| model | u' | g' | r' | i' | z' |
|---|---|---|---|---|---|
| shared k + per-night zero point | +0.86 | −0.18 | −0.11 | −0.07 | +0.03 |
| + per-night linear drift | +0.16 | +0.11 | −0.07 | −0.04 | +0.13 |
| 2024-04-16 alone (cleanest night) | −0.46 | −0.20 | −0.08 | −0.03 | +0.03 |

The cause is structural and is why more nights cannot help: the target is
southern (dec −32.8) seen from Lulin at +23.5, so it is setting from the moment
it rises. Airmass climbs monotonically with time on *every* night, so a
per-night transparency term and the shared extinction stay collinear on every
night. Only the ordering (falls towards the red) survives, as on the single
night. `presets.json` keeps the site-wide 0.17 fallback and this question stays
open — now with four nights of evidence that it is the geometry, not the weather
on one night, that defeats it.

**What would actually close it — the data to ask for.** Not more of the same:
more setting-target nights add no lever. The degeneracy breaks only when airmass
stops tracking time, which needs one of:

- **a target that transits high at Lulin** (declination near +23), so airmass
  falls then rises within a night and the transparency drift separates from the
  airmass term; or
- **the classic standard-star method**: several standard fields at a spread of
  airmasses interleaved through one night, so multiple airmasses are sampled at
  each instant and airmass is decoupled from time by design; and in either case
- **a genuinely photometric night**, which only 1 or 2 can actually verify.

This is new observation, not reduction of what is on hand — it belongs with the
"data to obtain" items, not with anything closable now. It is also not a release
blocker: the 0.17 site fallback is documented and defended, and the value is a
refinement, not a correctness fix.

`presets.json` therefore still carries the single site-wide 0.17, and
`test_slt.py` asserts the per-band values are *absent* so they cannot be
reinstated quietly. Evidence and numbers in `slt.py`'s `WHY_NO_EXTINCTION`.

**What would settle it.** The same request as before, with one condition added
that turned out to matter more than the airmass range: a night that is
photometric *throughout*, verified by returning to the same airmass at the end
and finding the same zero point. Ideally both rising and setting, so the airmass
term and any residual time drift are not degenerate.

## 5. SLT has no photometry at all — CLOSED

**Settled by the same SN2024ggi/SLT night.** SLT's per-band `optical_throughput`
(the implied optical train, `T_sys / (QE * filter_transmission)`, same
convention as LOT's rows):

| band | optical_throughput |
|---|---|
| u' | 0.101 ± 0.018 |
| g' | 0.323 ± 0.015 |
| r' | 0.474 ± 0.022 |
| i' | 0.373 ± 0.025 |
| z' | 0.122 ± 0.007 |

The guessed 0.804 was wrong in the direction this file already suspected — SLT
is *not* twice as efficient as LOT; its real numbers (0.10-0.47) sit in the same
range as LOT's own measured 0.27-0.48. That conclusion is robust to the
transparency problem in question 4: it is a factor of two, and the drift moves
these values by about 15%. The individual per-band numbers are softer than their
quoted errors suggest, because `zp0` and `k` trade off in the same fit and
question 4's contamination therefore reaches them too. `telescopes.SLT.telescope.optical_throughput`
now carries the geometric mean of these five (0.234) as its fallback, the same
role LOT's 0.381 plays. `secondary_mirror_diameter = 0.12` remains unpublished —
this closes the throughput question, not the geometry one.

**A real bug found while wiring this in.** `presets.json`'s per-filter telescope
override had no telescope of its own: `_overlay()` applied whichever
telescope's number was on a filter regardless of which telescope was actually
selected, so `SLT + Sloan_r'` was silently returning *LOT's* measured 0.568.
Latent until now because only LOT had ever written to these fields. Fixed by
keying `FilterEntry.telescope` by telescope catalogue id (`castorCLI/presets.py`).

## 6. SOPHIA's dark current at −80 °C — Closed to an upper limit

**Measured, and the honest answer is "too small to see."** 20 real −80°C, 300s
dark frames arrived. With no bias frame to subtract the mean level against,
dark current was measured through the frame-to-frame *variance* instead: it
should equal `read_noise² + dark_rate × exptime`. The measured variance (48.4
e-²) came in *below* read-noise-squared (62.4 e-², from the 7.9 e- read noise
measured elsewhere in this suite) — statistically solid (SE of the median
0.03 e-²), not just noisy. Dark current at −80°C is too small for 20×300s
frames to resolve against this camera's own read noise; this is an upper
limit, not a detection.

**What changed anyway.** The guessed 0.01 e-/pix/s — forty times the
datasheet's −90°C figure of 0.00025 with no source — is replaced with 0.001,
the datasheet figure scaled to −80°C by the same halving-interval method
(4.5-5.9°C/halving) already used for the ASI2600MC. This estimate is
*consistent with* the non-detection above, not contradicted by it, so it
replaces the guess as DERIVED rather than staying a GUESS. As before: very
little in practice either way — at 300s even the old 0.01 e-/s contributed only
3 e- against a sky of ~750.

## 7. LOT's own u' filter is still unmeasured — CLOSED for throughput

**Measured, and a ninth of what was assumed.** The pipeline's
`Calibrated_Science` folder holds LOT u' frames the 123-frame set did not:
EP261006a 2026-10-10 (1 x 300 s, X 1.22) and GRB261011A 2026-10-11 (4 x 300 s,
X 1.50 -> 1.41), moon down on both. Against Gaia DR3 synthetic SDSS u (GSPC),
8 isolated stars a frame, corrected from the 2.5-FWHM aperture to total flux
(0.91, question 20), the zero point above the atmosphere is 21.03-21.07 on both
nights: 0.11 of what CASTOR predicted from LOT's band-free 0.381. SkyMapper u
agrees to 1-2%. The sky is down by about the same factor (0.085 of predicted
counts, 22.9-23.2 mag/arcsec² against the preset's 22.73), so the deficit is in
what the telescope collects, not in the sky or the units: the calibrated sky
matches raw minus dark times 0.92 e-/ADU.

`presets.json` now carries `Sloan_u.telescope.LOT.optical_throughput` 0.043
(T_sys 0.037), and with it CASTOR reproduces all five frames' zero points to
2%. Before it, a 300 s LOT u' frame at X 1.4 and 1.4" seeing read an SNR 5 limit of
u' 22.5; with it, 20.45, and u' = 23 at SNR 5 takes about 100 such frames.
`reduce_lot_calibrated.py up` and `fetch_lot_catalogs.py` reproduce the
numbers; the frames stay out of the repository.

**z' came with it, and fell back to the same 0.381.** The same two nights hold
36 calibrated LOT z' frames (`zp_Astrodon_2019`; 10-10 1 x 300 s, 10-11 5 x 60 s
and 30 x 90 s, X 1.41 -> 1.65). Against Gaia synthetic SDSS z, ~19 stars a
frame, corrected to total flux (0.95), the throughput is 0.075; SkyMapper z
gives 0.076 and Pan-STARRS z 0.080, the last narrower than SDSS z and the LOT
filter. The 10-11 frames alone fit k 0.057 against the preset's 0.05, and the
sky is 18.75 mag/arcsec² against 18.71, so only the throughput was wrong. It is
`Sloan_z.telescope.LOT.optical_throughput` 0.075 now (T_sys 0.064); the 300 s
SNR 5 limit at X 1.4 and 1.05" moves from z' 21.9 to 21.0. Most of the factor
five is question 13: the datasheet puts SOPHIA at 28% in z', not 0.85, and what
remains (~0.6) is near SLT's own z' ratio (0.251 / 0.349 = 0.72; 0.52 before
question 19). With this every Sloan band carries a LOT throughput, and LOT's
0.381 is only a fallback.

**What is left.**

- k is SLT's 0.44, not LOT's. Two nights alone imply 0.50, which is no fit. The
  EP260321a run (19 nights, 2-6 u' frames each, 2026-03-22 to 04-26) is the set
  that would give LOT its own, and it is not yet in hand. A k of 0.50 instead of
  0.44 moves the throughput by about 8% at X 1.4.
- u' has not converged by 6 FWHM: 5 -> 6 FWHM still gains 3% (z' 0.6%), so
  0.043 may be 2-3% low.
- Why u' is so low — ASK. SLT's u' is 0.205 against its own band-free 0.349, a
  factor 1.7 (2.3 before question 19); LOT's is a factor 9. Candidates are the SOPHIA CCD's response at
  350 nm (the preset's QE is one flat 0.85, question 13), the corrector glass, the
  mirror coating, or `up_Astrodon_2017` itself. Whoever looks after LOT is who
  can say.
- The filter curve: Lulin still publishes none for `up_Astrondon_2017`, so the
  bandpass is SLT's 2018 u'. The measured throughput absorbs any difference, at
  the colours of the reference stars.
- Single-frame sky noise is 15-30% above what read noise and sky predict
  (9-10 e- against 7.8), not yet explained.

## 8. Sky and throughput are tables where the physics is a curve — BUILD

Both are now stored per filter, which works and is honest, but a filter-indexed
lookup cannot express a spectrum. Doing it properly — a sky spectrum and a
throughput curve integrated against the real bandpass — closes four other things
at once:

- **the sky's growth with airmass, which is band-dependent.** Flat matches LCO
  exactly and stopped the double-counting that used to make it *fall*, but the
  sky does grow: from X=1.1 to X=2.0 SkyCalc puts it at +23% in g' and +58% in
  i'. The ratio between those is the whole point — i' is mostly upper atmosphere
  and airglow, emitted inside the column and lengthening with it, while over half
  of g' is zodiacal light, which arrives from outside and is extinguished
  instead. A scalar fitted in one band is wrong in every other. Strict xfail in
  `test_eso.py`.
- **the moon model has no colour.** Krisciunas & Schaefer is Johnson V and the
  only band dependence CASTOR gives it is the extinction coefficient. Moonlight
  comes out far too blue and nearly vanishes in the near infrared, where a full
  moon is under-counted by roughly a factor of ten.
- **`target.sed` is never read.** The schema accepts and validates it (ATBD 3.2)
  and the flux unification path ignores it, so a field the API advertises does
  nothing.
- **the blackbody SED is hidden in the GUI**, for the same reason.

The 2026 project slides record why this was deferred, and the reasons still
hold: spectral data is incomplete, uncertain inputs make debugging impossible,
and the rectangular approximation meets current precision needs.

## 9. Zodiacal light is not modelled — BUILD

**Partly closed.** `mu_sky = -2.5 log10(Flux_dark + Flux_zodi + Flux_moon)` now
has the term. `Flux_zodi` is zero unless a profile carries `zodiacal_share`;
Lulin's g'/r'/i' are the only bands that do — queried from SkyCalc at the
sightline our own photometry looks down and rescaled to Lulin's measured
brightness, zodiacal light plus scattered starlight is **27% of a moonless g'
sky**, 27% of r' and 14% of i' (`skycalc.AT_LULIN`; the uncorrected Paranal
figures are 53 / 35 / 16 — see question 16 for why Lulin's are smaller).
`presets.json`'s `mu_dark` for those three bands is now the *local* component
only (21.79 / 21.26 / 20.20, up from 21.44 / 20.92 / 20.04), and the engine adds
the zodiacal share back on top, sized to wherever the target actually is —
`castor.moon.ecliptic_latitude` and `ZODIACAL_LATITUDE_SHAPE` — rather than
baking in the one sightline the frames happened to look down.

**What is left.** The shape table is one curve averaged across g'/r'/i' (they
agreed to within 11%, not identically) and holds only near the one solar
elongation SkyCalc was queried at (130°); neither dependence is modelled beyond
that. `background_dominance_factor` (question 12) and the moon's own colour are
untouched by this. See `src/castor/moon.py` for the full derivation.

## 10. Galactic background is not modelled — BUILD

**Partly closed, less than question 9.** Integrated starlight and diffuse
galactic light are folded into the same split as the zodiacal term above —
`zodiacal_share` is named for what it lumps together, "zodiacal *and starlight*"
— so the double-counting this question warned about (`mu_dark` is a *measured*
ground-level brightness and already contains both) is now avoided rather than
committed, and both components leave `mu_dark` together.

**What is left, and it is the real gap.** Only the zodiacal piece has its own
correct pointing dependence: `ZODIACAL_LATITUDE_SHAPE` is a function of ecliptic
latitude, which is right for zodiacal light and not for starlight, whose real
dependence is on *galactic* latitude. The starlight share currently rides along
scaled by the zodiacal shape — a documented approximation, not a galactic
background model. Untangling the two needs their separate shares as a function
of their own coordinate, which SkyCalc can supply but nothing here has queried
for yet.

## 11. Readout overhead is not modelled — BUILD

CASTOR returns integration time. An observer planning a night needs elapsed time,
and both prototypes reported it: 2005 as two named modes, 40 s and 2 s; 2011 as a
readout-frequency table per camera. Neither the schema nor `presets.json` has a
place to put it. This is a feature the ancestor had and the refactor dropped.

The response now reports `core.total_exp_time`, t_single × N. That is integration
time, not elapsed time: it is the quantity this item would add overhead to, not
an answer to it.

## 12. `background_dominance_factor` has no source — DECIDE

The optimal single exposure time uses a default of 1.0, the crossover where
background shot noise just overtakes read noise, and `physics.py` says so in its
own docstring: "Provisional default — not yet backed by a specific reference
guideline, revisit before relying on it for real observation planning." Either
find a reference, or decide the crossover is the right convention and say so in
the ATBD.

**Narrowed.** For a long time that warning was nowhere but the docstring, and
1.0 was the only value a request could get. k is now a request option,
`options.background_dominance_factor`, echoed back as
`core.background_dominance_factor`, and a time series, which reports t_opt at
every step, takes and echoes the same option. The schema and ATBD 4.3.5 both call
the default provisional, and 4.3.5 states what each k costs — at t_opt, read noise
raises the per-pixel noise by p = √(1 + 1/k²) − 1, 41% at the default and 5% at
k = 3.1235. A caller with a convention of its own can now state it.

**What is left** is the question as asked: the *default* still has no source.
Choosing one is choosing a penalty on behalf of every caller who does not set k,
and it moves every such caller's `optimal_exposure_time`, so it should arrive
with the reference that justifies it.

## 13. SOPHIA's quantum efficiency is one flat number — BUILD

`presets.json` gives 0.85 for every band; the datasheet curve reads 90 / 96 / 87 /
28% at g' r' i' z'. The datasheet is now pinned to the right column — the -152,
whose sensor is the 15 µm one — but its QE curves are a chart, not a table, so
the four numbers above remain read off a rendered page. In g'r'i' this is harmless because the measured band
throughputs absorb it. Since 2026-11-18 so do u' and z' on LOT (question 7): z'
measures 0.20 of the fallback, which the 28% QE explains most of. What is still
exposed is a band or telescope with no measured throughput, multiplied by a QE
that is wrong by a factor of three in z'. Fixing it properly is part of
question 8; labelling it is not.

## 14. The VLT profile is mostly invention — DECIDE

**Partly closed.** VLT had no `environment` at all — no location, no sky — while
every amateur-gear question this session was busy asking who could source one.
The difference is that Paranal's site is not a question: it is one of the most
precisely documented observatory locations there is, and leaving it unset was
an oversight from treating VLT like a genuinely portable hardware family
rather than what it actually is, a fixed installation.

It now has one, fully sourced. Location and `mu_dark` are ESO's own published
figures (Paranal astroclimate page, Table 1: zenith-corrected V-band mean from
3900 FORS1 images over 174 nights). `extinction_coeff` is Patat et al. 2011's
measured spectral extinction curve for Paranal, integrated against V_HIGH+114's
own measured transmission curve rather than read off a table by eye —
`eso_etc.paranal_extinction_for_filter()` reproduces it, and
`test_paranal_extinction_falls_toward_the_red()` guards the transcription.

Twelve of fifteen *instrument* values are still `GUESS` — the telescope's
secondary and focal length, the CCD's pixel pitch and QE, both filters'
centres and bandwidths. It is still not the default, still selectable, and a
user who picks it still gets an instrument assembled mostly from numbers
nobody sourced. Source them, mark VLT in the GUI as a demonstration profile,
or drop it — that decision is unchanged.

## 15. FORS2's throughput is a fudge that works in one band — BUILD

`presets.json` gives optical throughput 0.771 and QE 0.781, a product of 0.602
where ESO's own rates imply about 0.36. `v_HIGH+114` agrees to 8% only because a
0.51 "filter transmission" absorbs the difference; `g_HIGH+115` over-predicts by
148%. The fix is real per-component numbers, not a different fudge. Strict xfail
in `test_eso.py`.

It is the same disease the project diagnosed in the original prototype and named
*"Hidden Errors (Two Wrongs Make a Right)"*, and question 2 is a second instance:
an unknown secondary cancelling a fitted throughput.

## 16. Everything measured here looks in one direction — OBSERVE

**Measured.** 123 frames over 18 nights, and one target: the headers give four
names — AT2025wny, SN2025wny, ZTF25abnjznp, 20251017-AT2025wny — to one
supernova. Ecliptic latitude spans 0.1°, galactic latitude 0.1°, solar elongation
7°.

**What it costs.** The measured `mu_dark` values, 21.44 / 20.92 / 20.04, are not
Lulin's dark sky. They are Lulin's dark sky *towards ecliptic +16 and galactic
+21*, where zodiacal light and scattered starlight are a large share of the
total. Corrected to Lulin's own brightness, the full swing from the ecliptic
plane to the pole is **0.17 mag in g'**, 0.19 in r' and 0.10 in i', saturating
above about 60° of ecliptic latitude. `presets.json` carries one number per band and has no way to
say which direction it applies to. This is a known bias in a shipped value,
which makes it worse than questions 9 and 10 — those are merely missing.

It also means those two questions cannot be *calibrated* here at all, only
modelled. A model can still be anchored, and the anchoring turns out to be
cheap: SkyCalc answers for this exact sightline, so the measured value stays the
absolute reference while the model supplies only the variation. The obvious
objection — that SkyCalc has no Lulin, only ESO sites — bites less than it looks. Altitude is
irrelevant — across La Silla, Paranal and Armazones, 2400 m to 3060 m, the
component shares move by 0.1 percentage point. Geography is not, and the check
is direct: SkyCalc's moonless Paranal sky at our sightline is 22.16 / 21.21 /
20.21 AB mag/arcsec² in g'r'i' where the frames measure 21.44 / 20.92 / 20.04.

**Lulin is brighter in every band, by 0.72 / 0.29 / 0.17, and the colour says
what it is.** Airglow lives in the near-infrared OH bands, so an airglow excess
would be red-weighted; this is monotonically the other way. That is scattered
artificial light or aerosol, and SkyCalc has no term for either at a site it does
not have.

It does not block the correction, because zodiacal light is interplanetary and
therefore identical from both mountains. Lulin's total is measured and 1.94×
Paranal's in g', so the zodiacal share is smaller by exactly that ratio and the
pointing term shrinks with it. What it *does* mean is that the excess is a third
component nobody has characterised, and artificial light scatters worse towards
the horizon and towards towns — so the real sky at Lulin varies with azimuth and
elevation for a reason no model here contains, and 123 frames down one sightline
cannot separate it. `skycalc.AT_LULIN` holds the corrected numbers,
`skycalc.LULIN_VS_PARANAL` the comparison, and `skycalc.query()` regenerates
both.

**What would settle it.** Fields spread in ecliptic and galactic latitude — which
the airmass night in question 4 could carry for free if the fields are chosen for
it rather than for convenience.

**A second attempt, from the observatory's own nightly archive.** Unlike
SN2024ggi, this archive isn't locked to one target — each night's `janet/`
folder holds whatever the night's targets were, spread across the whole sky.
Four nights (2023-06 to 2024-02, the Andor DU934P camera era, to stay on the
plate scale and QE this suite already has) gave 8 targets from ecliptic -43° to
+74° and galactic -82° to +69° — real spread, reduced from raw frames (bias,
dark, flat, all from each night's own calibration set) rather than pre-reduced
ones. Building this surfaced the same two conversion bugs the correction above
describes, independently, before they could contaminate anything new.

**Still only one clean point, and this one disagrees with itself.** Of 8
targets, 7 were taken with the moon well above the horizon (moon_alt up to
+85°) — the same wall question 4's "what would settle it" already ran into.
The one exception, AT2023jac (ecliptic +74°, galactic +38°, moon 38° below the
horizon, X=1.14, against Pan-STARRS — no cross-catalogue systematic this time):

| band | measured | model predicts | difference |
|---|---|---|---|
| g' | 21.07 | 21.58 | **+0.51** (brighter) |
| r' | 20.78 | 21.05 | **+0.27** (brighter) |
| i' | 20.44 | 20.10 | **-0.34** (fainter) |

g' and r' brighter than predicted is the same direction as every excess this
file has found; i' going the other way is not, and n=1 target with no repeat
measurement can't settle whether that is real or a bad frame. Recorded as
found, not smoothed over.

**The pattern holding across three attempts is the finding.** Real archival
data, mined for whatever nights happen to be moonless, keeps landing on one or
two usable points per pass — not because the archive is small, but because
nobody was observing *for this question*. Settling it needs time allocated on
purpose: moonless, low airmass, fields chosen for ecliptic/galactic spread.
Everything else here is a byproduct of other people's supernovae.

**A first, inconclusive look, from the SN2024ggi field (ecliptic -34°).** Sky
brightness measured the same way as everything else in this file (whole-frame
sigma-clipped median, converted through the same SkyCalc-calibrated zero point
as questions 4 and 5) correlates strongly with airmass in this dataset — moon-
free frames past X~3.4 read 1.4-2.9 mag brighter than the two moon-free, near-
zenith ones (X=1.81), which is horizon light pollution and airglow path length,
not zodiacal light, and lines up with the "worse towards the horizon" excess
already named above. The only clean, comparable point — r', X=1.81, moon 40°
below the horizon — measures **20.68**; the zodiacal model (question 9) predicts
**21.00** at this pointing. n=2, and both figures carry the SkyMapper-vs-Sloan
systematic questions 4 and 5 already flag, so this is not a real test of the
model either way — but a *measured brighter than predicted* result is the same
direction as the unexplained excess this question already describes, not a new
contradiction. (An earlier pass at this got 20.50: the sky-to-surface-brightness
conversion multiplied by the frame's `GAIN` keyword, which is wrong — the zero
point is already calibrated in raw ADU counts, so re-scaling only the sky side
by gain mixed two unit systems — and used a fixed 0.76"/pix, which is LOT/DU934P's
plate scale, not this specific frame's; this archive turns out to span three
camera bodies on the same telescope over the years, with different chips and
pixel scales. Both are fixed by reading everything from the frame's own WCS and
never introducing gain into a ratio zp already accounts for — see
`castor.moon`-adjacent scratch scripts, not committed here since they are
analysis, not the engine.) Settling question 9's shape needs the same thing this
question already asks for: fields chosen for ecliptic/galactic spread, at low
airmass, on purpose.

---

## Building 9, 10 and 16: the plan, with the numbers already in hand

**Done for 9, most of 10; 16 is still OBSERVE.** Written out because the
measuring was done and only the coding was left; the plan below matches what
shipped, step for step. One thing changed from the plan: `Flux_zodiacal` had to
be independent of `auto_calc_background` rather than living inside it —
gating it behind the same flag as the moon would have meant the GUI's default
(that flag off) silently under-counted the sky for every preset carrying this
split, the exact failure mode this whole file exists to catch. See
`moon.apply_zodiacal_baseline`. Question 10's starlight component is split out
(no more double-counting) but rides on the zodiacal shape rather than its own
galactic-latitude model — see question 10 above for what that leaves open.

**The target.** `mu_sky` gains a term and `mu_dark` changes meaning:

```
mu_sky = -2.5 log10( Flux_local(mu_dark) + Flux_zodiacal(pointing) + Flux_moon )
```

where `mu_dark` stops being "the dark sky" and becomes **airglow, upper
atmosphere and Lulin's own light pollution** — everything emitted or scattered
below the top of the atmosphere. Zodiacal light and scattered starlight leave it
and are computed from where the telescope is pointing.

**Step 1 — take the interplanetary part out of the measured values.** Already
computed: at Lulin, zodiacal plus starlight is 27.4% of the g' sky, 26.7% of r'
and 13.7% of i' (`skycalc.AT_LULIN`). So the three band `mu_dark` entries in
`presets.json` become

| band | now (total) | becomes (local only) |
|---|---|---|
| g' | 21.44 | **21.79** |
| r' | 20.92 | **21.26** |
| i' | 20.04 | **20.20** |

and their provenance changes from MEASURED to DERIVED, since a model supplied
the split. The site-wide fallback 21.5 and u' have no measurement to split and
should stay as they are, labelled.

**Step 2 — give the engine the pointing.** It already has what it needs:
`target.coordinates` and the observation time are how airmass is computed, so
ecliptic latitude and solar elongation are a coordinate transform away, no new
input. The zodiacal term is a function of those two and the band.

**Step 3 — the zodiacal model itself.** `skycalc.query()` regenerates it for any
geometry. A table over ecliptic latitude at a few elongations, interpolated,
is enough — the dependence is smooth and saturates above about 60° of ecliptic
latitude. The whole swing is 0.17 mag in g', 0.19 in r', 0.10 in i', so this is
a correction and not a rewrite.

**Step 4 — what will break, and should.** `test_provenance.py` fails on any
changed preset until the table is updated. `test_lulin.py` asserts CASTOR
reproduces the measured sky to under 0.5%; that comparison has to move to the
new decomposition or it will be comparing a local-only `mu_dark` against a total
measurement. Anything asserting `mu_dark` is a scalar per band needs the
pointing argument threaded through.

**What this still will not do.** The light pollution in step 1 is folded into
`mu_dark` as if it were isotropic, and it is not — artificial light scatters
worse towards the horizon and towards towns. That part stays uncharacterised
until there are frames pointing in more than one direction, which is why 16 is
an OBSERVE and not a BUILD.

**Do not** compute zodiacal light and add it to the present `mu_dark`. That
counts a quarter of the sky twice, and it is the same error the extinction term
made.

---

## 17. Solve-for-time ignores the correlated flatness-noise ceiling — CLOSED

**Was:** the 2% SLT background-flatness term is correlated across a stack, so it
creates an asymptotic SNR ceiling that `calculate_total_snr()` implemented
correctly, but `solve_required_exposures()` returned `(target_snr / single_snr)^2`,
which assumes every noise term averages down as the square root of the frame
count. For the fixed near-zenith case (SLT/DU934P, r', AB=20, 120 s frames,
requested SNR 20) the calculator said six frames were required and then reported
an achieved SNR of only 14.44 — its own model put the asymptotic ceiling below
20, so no number of frames could satisfy the request.

**Fixed.** `solve_required_exposures()` now inverts the full relation
`SNR(N) = N*a / sqrt(N*L + N^2*F^2)`, taking the ceiling from a new
`calculate_flatness_snr_ceiling()` (`SNR_ceil = Rate_src / (f * Rate_sky * N_pix)`).
When the ceiling is infinite (`f = 0`) it collapses to the old square-root law;
when `target_snr >= SNR_ceil` it returns `+inf`, and the calculator translates
that into an explicit unreachable response: `target_reachable = false`,
`required_exposures = null`, `total_snr` set to the ceiling, and a warning. The
`CoreResult` schema carries `snr_ceiling` and `target_reachable`; the CLI and GUI
both surface the unreachable state; the batch path reports unreachable timestamps
as `None` gaps. `test_solve_time_floor.py` is now a passing regression covering a
reachable target that meets its request, an unreachable target that is flagged,
and the `f = 0` control. Derivation in ATBD §4.3.3.

## 18. Colour (Bayer) cameras are modelled as monochrome — BUILD

**Found 2026-10-02**, not in Lulin data. An outside trial used CASTOR to predict
single-frame SNR for a colour DSLR (a 6D). Run as shipped, with the camera
entered as monochrome, the prediction came out about √2 too optimistic. After
the trial calibrated the zero point from the same frames and adjusted by hand
for the Bayer pattern (half the throughput, pixel pitch ×√2), the median
measured/predicted SNR was 1.09. That fit tests noise only, because the signal
was calibrated from those frames, and the hand adjustment is an approximation.

**The gap.** `CameraSchema` has no colour filter array. Every pixel in the
aperture collects the band at `quantum_efficiency`. On a Bayer sensor only 1/2
(G) or 1/4 (R, B) of the pixels sit behind any one colour, and debayering
interpolates the rest, which correlates neighbouring pixels' noise.

**Already in the shipped presets.** Both cameras in the `other` profile,
ASI2600MC and ASI533MC, are colour (MC) sensors entered as monochrome with QE
0.8. That profile now carries a `caveat` saying so, shown by the GUI and the
CLI. It is a disclosure; the numbers are unchanged.

**What closes it.** A camera field naming the colour filter array and the
channel(s) a band uses. A decision about where noise is counted: raw CFA pixels
(simpler and honest) or debayered pixels (correlated). Then a check against real
colour-camera frames. Until then ATBD §5.3 states the limitation.

**Visible meanwhile.** The response's noise budget makes the ceiling readable
without the fix: `noise.single.signal / sqrt(noise.single.flatness_variance)` is
S/F (ATBD 4.3.6), and a caller can compare it with `target_snr` before trusting
`required_exposures`.

## 19. SLT is 30-70% more efficient than question 5 measured; QE per band — PARTLY CLOSED

**Measured (2026-11-18), with Kinder's own photometry** (`validation/slt_2026.py`).
Kinder ran AutoPhOT on calibrated frames with PSF photometry against Pan-STARRS
DR2, and its zero point inverts to T_sys. Two corrections went into that
inversion:

- **Gain.** The pixels are not what AutoPhOT took them for. Lulin's reduction
  divides back to ADU (`BUNIT adu`), and only an older version kept electrons.
  AutoPhOT read LOT's 0.92 but fell back to 1 for SLT's `'0.95 [electrons/ADU]'`.
- **QE per band** (new: `filters.*.camera` in presets.json). These values are
  read off Andor's published curves: BV for the DZ936, BEX2-DD for the DU934P.

| band | QE DZ936 / DU934P | optics via DU934P (2026-10-04) | via DZ936 (2026-11-09/16) | preset now | 2024-04-14 |
|---|---|---|---|---|---|
| u' | 0.19 / 0.42 | — | — | 0.205 (2024 T_sys 0.086) | 0.101 at flat QE |
| g' | 0.87 / 0.90 | 0.409 | 0.411 | **0.41** | 0.323 |
| r' | 0.95 / 0.91 | 0.669 | 0.604 | **0.636** | 0.474 |
| i' | 0.82 / 0.935 | 0.591 | 0.434 (1 frame) | **0.512** | 0.373 |
| z' | 0.33 / 0.50 | 0.347 | 0.232 (1 frame) | **0.29** | 0.122 |

**g' is the clean check.** Through each camera's own QE, the two cameras give
the same telescope to 0.5%. In i' and z', band QE shrinks the gap between
cameras from 1.6× and 2.3× (flat QE) to 1.4× and 1.5×. The rest probably comes
from the single DZ936 frame in each of those bands.

**The method was checked on LOT:** on a year of SOPHIA frames (SN2025wny) it
lands within 2–8% of LOT's 14-night presets.

**Same camera against itself:** the DU934P's 2026 T_sys is 1.3–1.7× its
2024-04-14 value. That night was calibrated against SkyMapper with no colour
term, and its transparency drifted by about 15%. Both are reasons it could read
low; together they still fall short of the difference.

**The camera history was wrong.** "DU934P, 2023-present" no longer holds.
Calibrated_Science has DZ936 frames from 2026-03-17 to 2026-11-16 and DU934P
frames from 2026-07-12 to 2026-11-02. The DZ936 is the one on the telescope now.

**No coating loss.** LOT's best nights *rise* from 2025-11 to 2026-09/10.

**Still open:**
- **k, and an estimate standing in for it.** The optics above were inverted with
  k = 0.17 in every band. presets.json now carries the k measured on the DZ936's
  2026-11-10 night (`slt_dz936.py`: g' 0.16, r' 0.07, i' 0.04, z' 0.05), and
  pairing that k with optics inverted at 0.17 would remove the atmosphere twice.
  So the preset moves each band to the measured k at one assumed airmass, X = 1.3
  (`slt_2026.k_rescale`): g' 0.404, r' 0.565, i' 0.438, z' 0.251, fallback 0.349.
  For X between 1.1 and 1.5 the moved DZ936 values are g' 0.405-0.407, r'
  0.526-0.546, i' 0.363-0.380, z' 0.197-0.205, against the 2026-11-10 night's
  own 0.411 / 0.539 / 0.401 / 0.206 at the same band QE: the gap between the two
  measurements is mostly k. What replaces the estimate: Kinder's per-frame zero
  points and airmasses, inverted with the measured k. Whether k changes from
  night to night is still unknown (question 4).
- **The DZ936 against its own night.** Counts above the atmosphere on
  2026-11-10, against the preset as it now stands: u' 1.8, g' 1.02, r' 0.96,
  i' 0.91, z' 0.82. g'r'i' are within 10%. z' is ~1.2x optimistic, because the
  preset is the two cameras' mean and the DU934P is stronger there; u' is ~1.8x
  pessimistic, because 0.205 comes from the 2024 DU934P night through the
  DZ936's BV QE (0.19), and the 2026-11-10 u' rests on SkyMapper with no colour
  term. Band QE (`filters.*.camera`) cannot hold a per-pair optical train, so a
  camera-keyed throughput override would close this; until then
  `test_slt_dz936.py` keeps the night's band response out of presets.json.
- u' has no 2026 measurement.
- i' and z' on the DZ936 rest on one frame each.
- SOPHIA's QE is still one flat number (question 13). LOT's band values were
  derived with it, so they stay consistent.

## 20. Older throughputs are aperture fluxes, not total fluxes — BUILD

**Found 2026-11-18**, measuring LOT u' and z' (question 7). CASTOR's throughput
is for a star's total flux; the engine works out itself what fraction lands in
the user's aperture. On the LOT u' and z' frames a 2.5-FWHM aperture holds 0.91
(u') and 0.95 (z') of the flux inside 6 FWHM, so `reduce_lot_calibrated.py`
now corrects to 6 FWHM. The earlier reductions do not: `lulin.py` (LOT g'r'i',
3 FWHM), `slt.py` and `slt_dz936.py` (2.5 FWHM) take the aperture flux as the
total, so those throughputs are probably 3-9% low, by an amount that depends on
the band's PSF wings.

**What closes it.** The same curve of growth in those reductions, from the
frames they already use (`data/raw/lot_sn2025wny`, `slt_sn2024ggi`,
`slt_at2026afqt`), and the presets, tests and report moved with it. A
re-reduction of every Lulin throughput, so it was left out of the u'/z' change.

---

## 21. Lulin's sky: KS91 had lost its Rayleigh term, SLT u' was 0.7 mag low — CLOSED

Measured on 1718 calibrated LOT and SLT frames (2025-01 to 2026-11, up to four
per target, band and night; `validation/lulin_recent.py measure`): the
sigma-clipped median sky of the central 1024 px in e-/s/pix, from each frame's
gain and BUNIT, against CASTOR's `sky_count_rate` for the same frame, time and
pointing. Pixel-to-pixel noise is 0.95-1.08 of photon plus read noise, so the
noise model was missing nothing but sky.

**The moonlight model was not KS91.** Its scattering function matched the
published f(rho) near 30 deg but had no Rayleigh constant (10^5.36 x 1.06), so
it fell to a quarter of KS91 at 90 deg and a sixteenth at 120: measured
moonlight over CASTOR rose from about 1 near the moon to 5-30 far from it, the
same in every band on both telescopes (an apparent "LOT stray light" of 2-3x
was this). `krisciunas_schaefer_1991` is now the published eqs. 3, 15, 20, 21;
measured over model is then flat at 0.8-1.2 across separation, phase and moon
altitude.

**And it was fed the wrong extinction.** KS91 scales with the V extinction it
was fitted with; CASTOR passed the band's own (r' 0.07, i' 0.04), cutting red
moonlight by 2.4-4. `moon_extinction_coeff` (Lulin 0.17) feeds it now; None
keeps the old behaviour elsewhere. The moon's colour is left to `moon_scale`:
u' 0.50, g' 1.20, r' 0.84, i' 0.80, z' 0.89 (median moonlit residual zero, LOT
and SLT pooled; they agree).

**SLT u' throughput was 0.7 mag low.** Three independent looks agree: SLT +
DZ936 zero points from Kinder AutoPhOT calibration stars on Gaia XP u (+0.72,
two frames, 12-13 stars each), transient zero points (+0.67), and the stars'
S/N at 11-17 mag (1.3x, source-limited). Put into the DZ936's QE, it made the u'
sky on that camera 0.73 mag too bright while the DU934P's stayed right; put
into SLT's u' optical train (0.205 -> 0.39) both cameras' skies agree. The
first pass had fitted SLT u' sky 0.71 mag bright: it was this throughput, which
is why `lulin_recent.py fit` goes throughput -> moonless sky -> moonlight.

**The moonless sky differs by telescope, a little.** `FilterEntry.sky` keeps a
telescope's own `mu_dark` where it differs from the band's by more than 0.05:
SLT g' 21.69, r' 20.96, i' 19.99; LOT i' 20.39, z' 18.89. Everything else runs
under the band's measured value.

Hold-out (fit on odd nights, judged on even, and the reverse), moonlit median
residual: -0.56..-1.05 mag before, -0.09..+0.14 after; typical |residual| per
frame 0.6-0.9 -> 0.12-0.26.

All 1718 frames, median [typical |residual|], mag:

| | moonless before | after | moonlit before | after |
|---|---|---|---|---|
| SLT g' r' i' | -0.11 / -0.29 / -0.21 | -0.01 / +0.01 / 0.00 [0.16-0.21] | -0.64 / -0.68 / -0.73 | -0.02 / +0.02 / -0.01 [0.14-0.16] |
| SLT u' z' | -0.71 / -0.01 | -0.02 / -0.01 | -0.68 / -0.33 | -0.01 / -0.07 [0.20-0.22] |
| LOT g' r' | +0.04 / -0.01 | +0.04 / -0.01 | -0.65 / -0.91 | +0.06 / 0.00 [0.14-0.22] |
| LOT i' z' | +0.19 / +0.18 | 0.00 / 0.00 | -0.70 (14) | -0.21 (14) |

Star test, independent of every fit: 9261 AutoPhOT calibration stars on 131
frames (blank sky, no host, no template), measured PSF S/N (sqrt(chi2_nu)
inflation removed) over CASTOR's, 14-20 mag: SLT u' 1.56 -> 0.92, g' 0.85 ->
0.95, r' 0.80 -> 0.90, i' 0.81 -> 0.89, z' 0.82 -> 0.84; LOT g' 0.72 -> 1.02,
r' 0.78 -> 0.96, i' 0.95 -> 1.03. Fainter than 20 the ratio climbs above 1
because only stars that scattered up pass AutoPhOT's S/N > 3 cut.

Transients (125 Kinder AutoPhOT points), SLT clear frames without template
subtraction: g' 0.74 -> 0.86, r' 0.81 -> 0.92, i' 0.94 -> 1.03, z' 0.93 -> 0.95.
Template-subtracted points stay at 0.3-0.6: the template's noise is not in the
model, by design. AutoPhOT's aperture S/N is 0.4-0.6 of CASTOR's because its
aperture is larger than 0.85 FWHM.

Open: LOT u' (5 moonless frames, +0.38) and LOT i'/z' moonlit (14 and 3) are
too thin to fit; SLT z' throughput reads -0.14 from 7 frames of stars but 0.0
from the transients, below `fit`'s 5-frame / 0.15 mag bar, and is kept.

## 22. Coating, a typical night and the delivered FWHM — CLOSED

**The coating has not aged measurably.** The lab's photometry pipeline left Pan-STARRS zero points for 4,107
LOT/SOPHIA frames on 214 nights, 2024-09 to 2026-09 (`.pp.csv` in `Calibrated_Science`). Against CASTOR's
zero point for each frame, nightly medians drift by -0.005 (g'), +0.008 (r'), +0.03 (i') and -0.08 (z')
mag/yr (Theil-Sen; z' rests on 73 nights). The pipeline's aperture zero points sit 0.3-0.6 mag below
CASTOR's for all of them alike, a fixed offset of its aperture and units, which is why only their trend is
used: Kinder AutoPhOT's PSF zero points agree with CASTOR to 0.05 mag (question 21).
`instrument.throughput_correction` therefore stays 1: the throughputs measured in 2025-11 are today's coating.
Re-check with the same data whenever the mirrors are recoated or a trend appears.

**Weather is the bigger term, so planning assumes a typical night.** Night to night the same zero point
scatters by 0.25-0.37 mag. The median night is 0.10 mag (x0.91 light) below the clearest tenth in g' r' i'
z' alike; the worst quarter 0.21-0.24 mag. `environment.transparency` multiplies the target's light (not the
sky, whose presets are already medians of real nights); Lulin presets 0.91, every other site 1 (clear), and a
host lets the observer change it.

**The image FWHM a plan should assume is the delivered one, per telescope.** `TelescopeEntry.median_fwhm`:
SLT 2.3" (Kinder AutoPhOT, 2,309 DZ936 frames 2026, quartiles 2.01-2.63), LOT 1.6" (95 frames 2026-11..12;
the lab pipeline's SExtractor FWHM reads 2.7" on 4,060 frames, a different definition). The site's
median seeing (1.4") was the default before, too sharp for SLT: a wider PSF means a wider aperture and more
sky in it. The GUI starts the FWHM field at the telescope's value and keeps a value the observer typed.

## 23. 2026-12 per-camera and altitude — CLOSED

Three things two experiments on 11,719 frames found (`lulin_recent.py measure`, 2024-03..2026-12; SLT DU934P
7,093, DZ936 1,597, LOT/SOPHIA 2,976), each judged on held-out nights (below).

**The moonless sky brightens toward the horizon, and the engine held it flat.** Binned by airmass, the
moonless residual (measured − CASTOR) falls 0.6-0.9 mag from X 1.05 to 2.25 in g'r'i'z', on all three
cameras and in every year (DU934P r': +0.20, −0.08, −0.23, −0.36, −0.61 at X 1.05, 1.35, 1.57, 1.85,
2.25); u' only about 0.2. With each night's median removed it is still there (−0.2 to −0.8 mag per airmass in g'r'i'z',
same sign in every camera, band and year). This is what a residual model's leaning on `target_alt` was.
Krisciunas & Schaefer (1991) eq. 2 predicts it with no free parameter: `X 10^(-0.4 k (X-1))`, X van
Rhijn's thin-layer path `(1 − 0.96 sin² Z)^-1/2`, the dark-sky half of the model the moonlight already
comes from; −0.23, −0.37, −0.52, −0.67 mag at those airmasses against the measured −0.28, −0.43, −0.56,
−0.81. `EnvironmentCondition.van_rhijn_share` applies it to the local (airglow + light-pollution) part of
the sky, the zodiacal part keeping its own pointing term; `mu_dark` is then the zenith sky. Lulin presets
1; every other site leaves it unset and keeps the flat sky (test_eso.py's FORS2 comparison is unchanged).
On the time-ordered night splits share 0.5 is worse by 0.015-0.024 mag moonless, and 1.25 better than 1 by only 0.001-0.008,
so the published 1 stands rather than a fitted parameter.

**SLT's two cameras see different skies.** Zenith moonless sky by period: DZ936 i' 20.36 / 20.44, z' 19.19 /
19.34 (2026-01..05 / 2026-11..12); DU934P i' 20.03-20.25, z' 18.70-18.94 in each of 2024, 2025,
2026-06..08 and 2026-08..11. DU934P is 0.15-0.4 mag brighter in i' and 0.3-0.6 mag brighter in z' in every
pairing. This is its deep-depletion red response and fringing, on top of the per-band QE the presets already
carry. `FilterEntry.sky` may now be keyed by a camera as well as a telescope, laid over it: camera →
telescope → band → site. `fit` gives a camera its own value only where it differs from its telescope's by
`--camera-tolerance` (0.1). Fitted on every year, DU934P, with most of SLT's frames, is within 0.1 of SLT
in every band, and DZ936 gets its own g'r'i'z'.

**How each change was judged.** Night splits, train/test 70/30 and 60/40. A night's frames are only ever on
one side, and nothing is fitted on test nights. Time-ordered (the earliest nights fit, the latest test) is
the score, because the sky drifts. Random night splits, 5 seeds per ratio, are a stability check. A change
is adopted only if it beats, on the time-ordered test nights at both ratios, the same fit without it trained
on the same nights. The presets on `main` are listed but are not a held-out baseline: they were fitted on
frames from 2025-01..2026-11, which include most test nights. Median |residual|, moonless / moonlit, all
frames:

| split (all 564 nights) | presets main (leaks) | old refit: every year, per telescope, flat | + van Rhijn | + van Rhijn + per camera (shipped) | van Rhijn + per camera, last 6 months |
|---|---|---|---|---|---|
| time 70/30 (test 2026-02-21..) | 0.219 / 0.260 | 0.335 / 0.298 | 0.265 / 0.253 | 0.234 / 0.257 | 0.228 / 0.258 |
| time 60/40 (test 2025-11-16..) | 0.235 / 0.235 | 0.344 / 0.295 | 0.262 / 0.233 | 0.262 / 0.233 | 0.282 / 0.241 |
| random 70/30, 5 seeds | 0.304 / 0.265 | 0.280 / 0.276 | 0.210 / 0.236 | 0.206 / 0.234 | 0.220 / 0.235 |
| random 60/40, 5 seeds | 0.309 / 0.265 | 0.283 / 0.274 | 0.210 / 0.234 | 0.205 / 0.233 | 0.220 / 0.236 |

- **Altitude term: adopted.** It wins at every split and ratio, in both pools below, moonless and moonlit
  (0.335 → 0.265 and 0.344 → 0.262 moonless on the time splits).
- **Per camera: adopted, judged on the 12-month pool.** The all-nights 60/40 training part ends 2025-11-15,
  before DZ936 was first mounted, so that split cannot test it: both fits give identical numbers. The
  12-month pool (each camera's last 12 months to 2026-12-14; DZ936 has 79 training nights) can. There, per
  camera beats per telescope at both ratios, moonless and moonlit: time 70/30 0.193 / 0.175 against 0.222 /
  0.182, time 60/40 0.231 / 0.193 against 0.254 / 0.197. On all nights, time 70/30: moonless 0.234 against
  0.265, moonlit 0.257 against 0.253.
- **Recent window: not adopted.** `lulin_recent.py fit --since/--until/--months N` exists, where N counts
  each camera's own last N months, because SLT's cameras take turns. It fails the rule. On the all-nights
  60/40 split, a 3-, 6- or 9-month window loses to every year (moonless 0.290, 0.282, 0.251 against 0.262):
  the window before 2025-11 is the bright summer. Inside the 6-month window the PR first shipped (each
  camera's last six months to 2026-12-14), the time-ordered test nights hold every DZ936 night, so the split
  is not meaningful there. Widened to 12 months, a 6-month window per camera loses to every year per camera
  (0.200 / 0.230 against 0.193 / 0.231 moonless). The window wins on random splits of the window and on one
  hand-picked cut (2026-10-14: 0.164 against 0.178), which is why it was first shipped. That is what the
  night-split rule exists to catch. The sky does drift, about 0.3 mag between 2024-25 and 2026, and DU934P
  is brighter in summer. A short window trades the year-to-year drift for the season, and on these data the
  season costs more.

**Shipped** (`fit --until 2026-12-15 --keep-moon`, every year): zenith `sky.LOT` u' 23.21, r' 21.20, i'
20.39, z' 19.11 (g' within 0.05 of the band's 21.79); `sky.SLT` u' 22.95, g' 21.74, r' 21.11, i' 20.26, z'
18.96; `sky.SLT_DZ936` g' 21.88, r' 21.26, i' 20.42, z' 19.26. The bands' own `environment.mu_dark` keep the
values question 21 measured. Per camera and band, for every split: the hand-over notes of this change.

**Left as they were.** `moon_scale`: refitting it under the new dark sky made later moonlit nights worse
(moonlit 0.148 → 0.29 on later nights) and it still moves between years and cameras. Extinction: within-night zero
point against airmass (Kinder AutoPhOT SLT 2026-11..12, lab pipeline LOT 2024-09..2026-09) gives g' 0.14,
r' 0.13-0.14, i' 0.00-0.20, z' 0.04-0.18 against the presets' 0.16 / 0.07 / 0.04 / 0.05 from one
photometric night. r' looks high in three of four subsets, but LOT's k judged on SLT's later nights, or
SLT's early nights on its later ones, moves the within-night scatter in g'r'i' by 0.001-0.005 mag either way, z' rests on
few nights, and the throughputs were derived with the current k; not clearly off and stable, so unchanged.

**Who can close what is left.** Anyone with the frames: rerun `fit` as nights accumulate, and judge any
change with the night splits above. A seasonal term (DU934P's summer) would be the next thing to test. Why 2024-25 was 0.3 mag
brighter (solar maximum airglow, light pollution or old calibration) is open; this change only stops
averaging it in.

## 24. 2026-12 full review: per-camera throughput, two gain faults — CLOSED

Every Lulin value in presets.json checked against all the frames: 21,551 sky frames (`lulin_recent.py
measure`) and 24,371 frame zero points against Pan-STARRS DR2 (`lulin_recent.py zp`, 3-FWHM aperture,
PS1 12-19 mag, per-star S/N > 30), 2024-03..2026-12, LOT/Sophia, SLT/DU934P and SLT/DZ936; plus
Kinder's AutoPhOT tables (u', limits) and the LOT pipeline's zero points. Judged as in question 23:
night splits 70/30 and 60/40, time-ordered as the score, 5 random seeds per ratio as a check, every
"before" refit on the same training nights.

**Two gain faults in the frames, not the engine.**
- *Gain 2.0 is wrong.* The photon-transfer slope of every frame headed 2.0 e-/ADU gives 1.0 (BUNIT adu)
  or 0.5 (BUNIT electron), against 0.93-0.97 x the header on every other frame; their sky reads
  0.4-0.6 mag and their zero point 0.7 mag off. 1,280 frames (both telescopes 2024-03/04, DU934P
  2026-05..09). `lulin_recent.py` skips them (`BAD_GAINS`).
- *DZ936 frames headed 1.088 are 0.95.* 2025-12..2026-11-06; photon transfer matches the 0.95 frames,
  and the zero point steps 0.12-0.15 mag at 2026-11-06/07 where the header changes (1.088/0.95 = 0.147
  mag). Read as 0.95 in both units (`TRUE_GAIN`). The `readout_saturation_level` values were already
  right. This matters to anyone using those headers, Kinder's pipeline included.

**Throughput: per camera, each camera's last 12 months.** Measured minus CASTOR's typical-night zero
point (clear x 0.91, measured k), median of nightly medians. DU934P's zero point rose 0.12-0.14 mag/yr
in g'r'i'z' over 2024-26 (Theil-Sen, nightly medians, 218-280 nights); Sophia and DZ936 are flat within
their errors. So a window, and per camera. Frame-weighted median |residual| on test nights:

| model (fit on training nights) | time 70/30 | time 60/40 | random 70/30, 5 seeds | random 60/40 |
|---|---|---|---|---|
| presets before (#64) | 0.092 | 0.088 | 0.097 | 0.095 |
| old method: per telescope, change only past 0.15 | 0.092 | 0.082 | 0.097 | 0.095 |
| per telescope, every year | 0.154 | 0.147 | 0.067 | 0.066 |
| per camera, every year | 0.036 | 0.069 | 0.059 | 0.057 |
| **per camera, last 12 months (shipped)** | **0.024** | **0.045** | **0.057** | 0.055 |
| per camera, last 6 months | 0.028 | 0.052 | 0.056 | 0.055 |

Per camera and band (time 70/30) the shipped fit is as good or better in 11 of 12 groups; Sophia i'
(98 frames) is 0.049 against 0.028. The mean over the 12 groups falls from 0.104 to 0.032.
`FilterEntry.telescope` may now be keyed by a camera, laid over the telescope's (as `sky` already was).
The telescope's value comes from its current camera (LOT from Sophia, SLT from DZ936); DU934P keeps
its own where it differs by more than 0.05 mag, which is every band:

| band | LOT (Sophia) | SLT (DZ936) | SLT_DU934P |
|---|---|---|---|
| g' | 0.313 → 0.350 (+0.121 mag, 106 nights) | 0.404 → 0.435 (+0.081, 93) | 0.460 (+0.141, 89) |
| r' | 0.568 → 0.543 (−0.048, 133) | 0.565 → 0.558 (−0.014, 101) | 0.611 (+0.085, 93) |
| i' | 0.312 → 0.308 (−0.014, 53) | 0.438 → 0.424 (−0.035, 93) | 0.522 (+0.191, 82) |
| z' | 0.075 → 0.077 (+0.026, 43) | 0.251 → 0.217 (−0.157, 88) | 0.316 (+0.249, 77) |

u' has no PS1 magnitude: AutoPhOT's u' zero points on DZ936 (14 nights) sit +0.05 mag from CASTOR's
typical night, so SLT's 0.39 stands; LOT u' has one night (−0.28) and stays. The aperture zero points
sit +0.005..+0.056 mag above AutoPhOT's PSF ones on the same DZ936 frames, a systematic of about
±0.03 the factors carry.

**The sky follows.** Implied sky moves by 2.5 log10 of the throughput ratio, so `fit` runs throughput
then sky (every year, van Rhijn share 1, as question 23 chose). With DU934P's throughput its own, SLT's
two cameras' moonless skies agree within 0.1 mag in u'r'i'z' (i' 20.46 / 20.54, z' 19.19 / 19.17):
question 23's 0.15-0.30 mag "DZ936 sees a darker sky" was DU934P's throughput. Moonless / moonlit
median |residual|, under the new throughput:

| model (fit on training nights) | time 70/30 | time 60/40 | random 70/30 | random 60/40 |
|---|---|---|---|---|
| flat, per telescope (pre-#64 method) | 0.238 / 0.256 | 0.278 / 0.259 | 0.238 / 0.254 | 0.250 / 0.257 |
| **van Rhijn, per telescope (shipped)** | **0.192 / 0.232** | **0.212 / 0.214** | **0.192 / 0.223** | **0.195 / 0.222** |
| van Rhijn, per camera (#64) | 0.210 / 0.233 | 0.212 / 0.214 | 0.197 / 0.224 | 0.200 / 0.221 |
| van Rhijn, per camera, last 12 months | 0.215 / 0.239 | 0.221 / 0.222 | 0.198 / 0.223 | 0.202 / 0.221 |

So the camera-keyed skies go (`fit --camera-tolerance 0.15` reproduces the file; the key stays
available). Shipped zenith skies: `sky.LOT` u' 23.24, g' 22.09, r' 21.17, i' 20.41, z' 19.26;
`sky.SLT` u' 22.97, i' 20.47, z' 19.18, g' and r' on the band's 21.79 / 21.26.

**Checked and left.**
- *van Rhijn share* 1: 1.25 is better on time splits by ≤ 0.01, worse on random ones.
- *zodiacal_share*: zero is mixed on time splits and worse on random ones.
- *moon_scale*: a refit (u' 0.55, g' 1.25, r' 0.8, i' 0.8, z' 0.65) is worse on test nights, by median
  or by median |residual| (the moonlit residuals are bimodal).
- *moon_extinction_coeff* 0.17: best of 0.10-0.25.
- *extinction*: within-night slopes over 484 nights give LOT g' 0.148, r' 0.076; SLT g' 0.143, r' 0.079,
  i' 0.045, z' 0.044 (r' 0.116 in 2026 on DU934P). Fitted on training nights they score
  0.0079 / 0.0086 against the presets' 0.0078 / 0.0089 (time 70/30 / 60/40): no better, so kept.
- *transparency* 0.91: the throughputs above are measured against it, so they absorb it.
- *median_fwhm*: LOT 1.63", SLT 2.37" (both cameras) over all zero-point frames; the presets' 1.6 / 2.3.
- *Pixel scale*: LOT 0.3841, DZ936 0.7895, DU934P 0.7604"/px from the frames, the focal lengths' to 0.1%.
- *Gain/read noise*: photon transfer agrees with the headers (0.93-0.97x, the flat-field deflation)
  except the two faults above. Dark current and full well cannot be tested on science frames.

**Limits.** CASTOR's 5σ point-source limit minus AutoPhOT's `limiting_mag_5s2n` on the same 1,104
unsubtracted frames, at each frame's measured FWHM: +0.38 mag under #64's presets, +0.43 under
these (DZ936 g' +0.44, r' +0.52, i' +0.71, z' +0.44, u' +0.02). The two define the limit differently
(CASTOR an optimal aperture on a known position, AutoPhOT injected-source recovery), so this is a
definition offset to report, not to fit.

**Who can close what is left.** Rerun `zp` and `fit --zp` as nights accumulate: DU934P's rise is the
fastest-moving number here. Why DU934P brightened (a coating, a window, a reflattening) is open.

## Traps

Not open questions. Recorded because each one looks like a source and is not, and
somebody will find it again.

**The 2011 prototype's Sloan tables are the Bessell tables shifted one slot.**
`sdss_g` ≡ `bessell_B`, `sdss_r` ≡ `bessell_V`, `sdss_i` ≡ `bessell_R`,
`sdss_z` ≡ `bessell_I` — four extinction coefficients and twenty sky brightnesses,
identical value for value. `sdss_z` also inherits `sdss_g`'s 1409 Å bandwidth
where Lulin's published curve measures 2780 Å. Asserted in
`test_lulin_prototype.py` so the claim cannot rot. Its centres and widths for
g'r'i' *are* sound, within 1% and 6% of measurement; only the Sloan-labelled
tables are placeholders.

**PinPoint's `ZMAG` in the frame headers cannot be used as a zero point.** It is
tied to USNO-B1.0 and sits 0.73 mag out in g', 0.21 in r' and 0.05 in i'.

**CASTOR and ESO pick different points on one aperture trade-off curve, worth
2.5%.** Matched apertures agree to under a percent, so the difference is the
choice of `aperture_factor` and nothing else. The 11% this entry used to claim
was measured without matching image quality first and so counted the PSF
difference as well; matched, the aperture is worth 2.5% and the PSF 4.2%.
Neither aperture is a defect: ESO's 1.03 FWHM is near-optimal for the
source-dominated case they publish, 0.85 wins by 9% under a full moon, and 0.85
is the one that stays within 3% of the best available at both ends.

**SOPHIA's datasheet has two columns and only one of them is ours.** The -132 is
the 13.5 µm sensor; the -152, ours, is the 15 µm one. An earlier pass through
this suite took the -132 column and carried its full well (100 ke- against 150),
its dark current (0.0001 against 0.00025) and its read noise into presets.json.
The full well was a 50% under-statement of the saturation limit.

**The old spec PDF still shows extinction applied to the sky.** `R_sky` in the
`ETC Core Formula` slides carries a `10^(-0.4 k X)` factor, because that document
was written by reading the prototype's code. `docs/ATBD.md` is the current spec
and no longer does. Four independent sources — LCO, ESO's opposite sign, and both
prototypes — say the sky does not carry the target's extinction.
