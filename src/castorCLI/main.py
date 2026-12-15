"""
castor — a command line over the exposure time calculator.

    python src/castorCLI/main.py calc --site lulin --ra 113.65 --dec 31.89 \
        --mag 18 --fwhm 1.5 --exp 300 -n 10

Written for callers who should not be inventing physics, which in practice means
agents at least as much as people. An ObservationRequest carries around thirty
required fields, and castor.schema deliberately gives several of them no default —
leaving aperture_factor undefaulted is how the contract makes a caller state it out
loud. A caller that answers a missing required field by picking a plausible-looking
number gets no error and no warning back, just a confident wrong SNR.

So this tool never quietly supplies a measurement. Every value it fills in comes
from one of three places, and it says which:

  * a named preset — a real site's own numbers (see presets.py),
  * a convention, listed in ASSUMPTIONS below and reported on every run,
  * the caller, via flags, --set, or a saved request file.

Anything still missing is an error naming the field, in the same format the HTTP
API returns, rather than a guess.

Run it straight from a checkout, the way server.py is run; the sys.path line below
is what makes that work without installing anything.
"""
import copy
import json
import math
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import click
from pydantic import ValidationError

_SRC_DIR = Path(__file__).resolve().parent.parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from castor import schema  # noqa: E402
from castor.calculator import run_calculation  # noqa: E402
from castorCLI import presets, provenance  # noqa: E402

# A result that saturates is still a computed result, so it leaves by the front door
# rather than as an error — but not with the exit code of an unremarkable success.
# Every caller checks the exit code; not every caller reads flags.is_saturated.
EXIT_SATURATED = 1
EXIT_INPUT = 3

# What this tool is willing to fill in, and why each one is a convention rather than
# a measurement. Reported on every run so that "the CLI chose this" never looks like
# "the observer meant this".
ASSUMPTIONS: tuple[tuple[str, Any, str], ...] = (
    ("target.morphology.type", "point", "a choice of contract, not a measurement"),
    ("target.sed.type", "flat", "a choice of contract, not a measurement"),
    ("target.brightness.type", "ab_mag", "the one brightness type needing no zero point"),
    ("instrument.throughput_correction", 1.0, "means no correction, not a measured one"),
    ("options.aperture_factor", 0.85, "photon-limit optimum; tight apertures need a stable PSF or aperture correction"),
    ("options.sky_annulus.inner_factor", 3.0, "clear of the PSF wings for a Gaussian; a real reduction may need more"),
    ("options.sky_annulus.outer_factor", 5.0, "wide enough that the sky estimate is not the dominant noise"),
    ("options.sky_annulus.estimator", "median", "what photometry pipelines almost always use, and it costs pi/2"),
    ("environment.auto_calc_background", True, "layers the real moon over the site's dark sky"),
)

# ==========================================
# Dotted paths
# ==========================================

MISSING = object()

def _get_path(data: dict, dotted: str) -> Any:
    node: Any = data
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return MISSING
        node = node[part]
    return node

def _set_path(data: dict, dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    node = data
    for part in parts[:-1]:
        node = node.setdefault(part, {})
        if not isinstance(node, dict):
            raise click.ClickException(f"Cannot set {dotted}: {part} is not a section.")
    node[parts[-1]] = value

def _deep_merge(base: dict, overlay: dict) -> dict:
    """Section-aware merge, so a preset's instrument does not wipe a file's target."""
    merged = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged

def _parse_set(item: str) -> tuple[str, Any]:
    if "=" not in item:
        raise click.BadParameter(f"{item!r} is not path=value.", param_hint="--set")

    path, raw = item.split("=", 1)
    try:
        # JSON first so numbers arrive as numbers and true/false/null work; a bare
        # word like Temp is not valid JSON and is meant literally.
        return path.strip(), json.loads(raw)
    except json.JSONDecodeError:
        return path.strip(), raw

# ==========================================
# Reporting
# ==========================================

def _format_errors(exc: ValidationError) -> str:
    """The same flattening server.py returns over HTTP, so a field named by the API
    is named identically here.

    Notes added to the error follow it in parentheses. presets.load() adds one naming
    the file a preset error came from, since a location starting at "profiles" says
    nothing about which of several files holds it; a request's errors carry none.
    """
    message = "; ".join(
        "{}: {}".format(".".join(str(part) for part in err["loc"]), err["msg"])
        for err in exc.errors()
    ) or "Invalid input"
    return message + "".join(f" ({note})" for note in getattr(exc, "__notes__", ()))

def _fwhm_hint(data: dict, site: str | None, catalogue: presets.PresetFile | None) -> str:
    """What to add when a request arrives without total_fwhm.

    The site median was once the fallback and is no longer applied, so a caller used
    to omitting the width needs telling which flag replaced it. A file saved under the
    old four-component contract already says what its width was; the combination is
    offered rather than applied, because the engine does not convert legacy requests.
    """
    old = [_get_path(data, f"environment.{name}_fwhm")
           for name in ("seeing", "diffraction", "optical", "tracking")]
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in old):
        total = math.sqrt(sum(v * v for v in old))
        return (f" (this request has the old four FWHM components, which combine in "
                f"quadrature to {total:.4g}\"; pass --fwhm {total:.4g} to keep that width)")

    hint = " (pass --fwhm, the expected stellar image FWHM in arcsec"
    median = catalogue.profile(site).median_seeing_fwhm if (catalogue and site) else None
    if median is not None:
        hint += f"; {site}'s median seeing of {median:g}\" is a reference, not a default"
    return hint + ")"

def _mark_modified(labels: dict[str, str], preset_instrument: dict[str, Any],
                   request: schema.ObservationRequest) -> dict[str, str]:
    """Flags each named piece of hardware whose numbers no longer match its preset.

    The header names the configuration a result came from. Once --set has changed a
    camera's read noise, printing "ZWO ASI2600MC Pro" alone claims a camera that was
    not the one calculated, so the name stays (it is still the starting point) but
    says it was edited.
    """
    marked = dict(labels)
    for section, preset_values in preset_instrument.items():
        if section in marked and getattr(request.instrument, section).model_dump(exclude_none=True) != preset_values:
            marked[section] = f"{marked[section]} (modified)"
    return marked

# Extended targets are read per square arcsecond in every brightness system
# (physics.calculate_extended_source_rate scales by the aperture area), so the unit
# has to say so or a total magnitude looks like a valid input.
_UNITS = {"vega_mag": "mag", "ab_mag": "mag", "jansky_flux": "Jy",
          "wavelength_flux": "erg/s/cm²/Å"}

def _header(labels: dict[str, str] | None, request: schema.ObservationRequest) -> list[str]:
    configuration = " · ".join(labels.values()) if labels else "custom configuration"
    brightness = request.target.brightness
    unit = _UNITS[brightness.type]
    if isinstance(request.target.morphology, schema.ExtendedMorphology):
        unit += "/arcsec²"
    described = getattr(brightness, "target_mag", None)
    described = (
        f"{brightness.type.replace('_mag', '').upper()} {described:g} {unit}"
        if described is not None
        else f"{getattr(brightness, 'flux_value', ''):g} {unit}"
    )
    return [
        configuration,
        "{} · {} at RA {:.4f} Dec {:+.4f}".format(
            request.environment.observing_time_utc.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            described,
            request.target.ra,
            request.target.dec,
        ),
    ]

def _results(request: schema.ObservationRequest, response: schema.ObservationResponse) -> list[str]:
    core = response.core
    single = request.options.single_exp_time
    frames = core.required_exposures if core.required_exposures is not None else getattr(request.options, "num_exposures", None)

    total_snr_note = "  (ceiling — target unreachable)" if core.target_reachable is False else ""
    rows = [
        ("Total SNR", f"{core.total_snr:.2f}{total_snr_note}"),
        ("Single-frame SNR", f"{core.single_snr:.2f}"),
    ]
    # The flatness floor caps the stack; worth showing whenever it bites, except
    # in the unreachable case where Total SNR already reports that ceiling.
    if core.snr_ceiling is not None and core.target_reachable is not False:
        rows.append(("SNR ceiling", f"{core.snr_ceiling:.2f}"))
    if core.required_exposures is not None:
        rows.append(("Exposures needed", f"{core.required_exposures}"))
    if frames:
        rows.append(("Total time", f"{frames * single:.0f} s  ({frames} × {single:g} s)"))
    # Off the default k the same label means a different convention, and a request
    # file can set k without the person reading this ever typing it — so say which.
    background_limited = f"{core.optimal_exposure_time:.1f} s"
    if core.background_dominance_factor != 1.0:
        background_limited += f"  (k = {core.background_dominance_factor:g})"
    rows += [
        ("Saturates after", f"{core.saturation_time_limit:.1f} s"),
        ("Background/read crossover", background_limited),
        ("Total FWHM", f'{response.diagnostics.total_fwhm:.2f}"'),
    ]
    return [f"  {label:<28}{value}" for label, value in rows]

def _emit_notes(assumed: list[tuple[str, Any, str]], ignored: list[str],
                response: schema.ObservationResponse, request: schema.ObservationRequest,
                caveat: str | None = None) -> None:
    """Everything the caller did not ask for goes to stderr, so stdout stays the answer."""
    # First, because it qualifies every number printed above it. A profile that
    # cannot be trusted for real planning has to say so where the person running
    # the calculation will see it, not only in the repository. One line each when
    # hardware from another profile brought its own along (see _caveat).
    if caveat:
        click.echo("\n" + "\n".join(f"CAVEAT: {line}" for line in caveat.splitlines()), err=True)

    if ignored:
        click.echo("ignored (a saved form holds more than a request does): "
                   + ", ".join(ignored), err=True)

    if assumed:
        click.echo("\nassumed (pass the flag or --set to state it yourself):", err=True)
        for path, value, why in assumed:
            click.echo(f"  {path} = {value!r}  — {why}", err=True)

    for warning in response.flags.warnings:
        click.echo(f"warning: {warning}", err=True)

    if response.flags.is_saturated:
        click.echo(
            "SATURATED: a {:g} s exposure passes the {:.1f} s full-well limit — "
            "the SNR above is not reachable in one frame. Lower --exp.".format(
                request.options.single_exp_time, response.core.saturation_time_limit
            ),
            err=True,
        )

# ==========================================
# Commands
# ==========================================

# Shared by every command that reads presets. Naming any file replaces the search
# path rather than adding to it, so a single --presets-file still means exactly
# what it always has; reading CASTOR's sites beside another file means naming both,
# or putting the other file on CASTOR_PRESETS_PATH.
PRESETS_FILE_HELP = ("Preset file to read instead of the shipped one and any on "
                     "CASTOR_PRESETS_PATH. Repeat to merge several, in order.")

@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def cli() -> None:
    """CASTOR — exposure time calculator.

    Exit codes: 0 ok · 1 the result saturates · 2 bad usage · 3 bad input.
    """

@cli.command()
@click.option("--site", help="Observing profile; fills in the site's sky and its hardware.")
@click.option("--telescope", help="Telescope within the site (default: the first it lists), "
                                   "or PROFILE/KEY to take one from another profile.")
@click.option("--camera", help="Camera within the site (default: the first it lists), or PROFILE/KEY.")
@click.option("--filter", "optic_filter",
              help="Filter within the site (default: the first it lists), or PROFILE/KEY.")
@click.option("--ra", type=float, help="Right ascension, degrees J2000.")
@click.option("--dec", type=float, help="Declination, degrees J2000.")
@click.option("--mag", type=float, help="Target magnitude (AB unless --set says otherwise); "
              "mag/arcsec² for target.morphology.type=extended.")
@click.option("--exp", type=float, help="Single exposure time, seconds.")
@click.option("-n", "--exposures", type=int, help="Number of frames; solves for SNR.")
@click.option("--snr", type=float, help="Target SNR; solves for the number of frames.")
@click.option("--fwhm", type=float, help="Total stellar image FWHM, arcsec; required unless the request or --set supplies it.")
@click.option("--time", "at_time", help="Observation time, ISO 8601 UTC (default: now).")
@click.option("--request", "request_file", type=click.Path(path_type=Path),
              help="Saved request to start from; '-' reads stdin. The web form's SAVE writes this shape.")
@click.option("--set", "overrides", multiple=True, metavar="PATH=VALUE",
              help="Override any field by dotted path, e.g. --set environment.mu_dark=20.8. Repeatable.")
@click.option("--presets-file", type=click.Path(path_type=Path), multiple=True, help=PRESETS_FILE_HELP)
@click.option("--json", "as_json", is_flag=True, help="Emit request, response and assumptions as JSON.")
def calc(site, telescope, camera, optic_filter, ra, dec, mag, exp, exposures, snr,
         fwhm, at_time, request_file, overrides, presets_file, as_json) -> None:
    """Run one exposure time calculation.

    Layered in this order, each winning over the last: --request file, --site preset,
    the flags above, then --set.
    """
    if exposures is not None and snr is not None:
        raise click.UsageError("--exposures and --snr are the two directions of the same question; pick one.")

    data: dict[str, Any] = {}
    labels = None
    catalogue = None
    preset_instrument: dict[str, Any] = {}

    if request_file is not None:
        data = _deep_merge(data, _read_request(request_file))

    if site is not None:
        catalogue = _load_presets(presets_file)
        try:
            fragment = catalogue.resolve(site, telescope, camera, optic_filter)
            data = _deep_merge(data, fragment)
            labels = catalogue.labels(site, telescope, camera, optic_filter)
            # A copy: _deep_merge hands the fragment's own dicts to data, and --set
            # below edits data in place, which would edit this reference with it.
            preset_instrument = copy.deepcopy(fragment.get("instrument", {}))
        except presets.PresetNotFound as exc:
            raise SystemExit(_fail(exc))
    elif any(name is not None for name in (telescope, camera, optic_filter)):
        raise click.UsageError("--telescope/--camera/--filter name entries within a --site.")

    # -n and --snr are not just values, they are the choice of which question is being
    # asked; the discriminator follows from the flag rather than having to be set twice.
    if exposures is not None:
        _set_path(data, "options.type", "solve_snr")
    if snr is not None:
        _set_path(data, "options.type", "solve_time")

    for path, value in (
        ("target.ra", ra),
        ("target.dec", dec),
        ("target.brightness.target_mag", mag),
        ("options.single_exp_time", exp),
        ("options.num_exposures", exposures),
        ("options.target_snr", snr),
        ("environment.total_fwhm", fwhm),
        ("environment.observing_time_utc", at_time),
    ):
        if value is not None:
            _set_path(data, path, value)

    for item in overrides:
        _set_path(data, *_parse_set(item))

    assumed = _apply_conventions(data)

    if _get_path(data, "options.type") is MISSING:
        raise click.UsageError(
            "Nothing to solve for: give -n/--exposures for the SNR of that many frames, "
            "or --snr for the frames needed to reach it."
        )

    # Worked out before validating, which may prune the old FWHM fields as extras.
    fwhm_hint = _fwhm_hint(data, site, catalogue)
    try:
        request, ignored = _validate(data, tolerate_extras=request_file is not None)
    except ValidationError as exc:
        missing_fwhm = any(err["loc"] == ("environment", "total_fwhm") and err["type"] == "missing"
                           for err in exc.errors())
        raise SystemExit(_fail(_format_errors(exc) + (fwhm_hint if missing_fwhm else "")))

    response = run_calculation(request)

    if labels is not None:
        labels = _mark_modified(labels, preset_instrument, request)

    caveat = _caveat(catalogue, site, telescope, camera, optic_filter) if (catalogue and site) else None

    if as_json:
        click.echo(json.dumps({
            "assumed": [{"path": path, "value": value, "why": why} for path, value, why in assumed],
            "ignored": ignored,
            "caveat": caveat,
            "request": json.loads(request.model_dump_json()),
            "response": json.loads(response.model_dump_json()),
        }, indent=2))
    else:
        click.echo("\n".join(_header(labels, request) + [""] + _results(request, response)))
        _emit_notes(assumed, ignored, response, request, caveat)

    if response.flags.is_saturated:
        raise SystemExit(EXIT_SATURATED)

@cli.command(name="presets")
@click.option("--presets-file", type=click.Path(path_type=Path), multiple=True, help=PRESETS_FILE_HELP)
@click.option("--json", "as_json", is_flag=True, help="Emit the preset file itself.")
@click.option("--bands", is_flag=True,
              help="Also show what each filter overrides. Lulin's most important "
                   "numbers live here, not on the site or the telescope.")
def list_presets(presets_file, as_json, bands) -> None:
    """List the sites and hardware --site can name. A * marks each catalogue's default.

    --telescope, --camera and --filter can also take an entry from another profile
    than the site's, written PROFILE/KEY.
    """
    catalogue = _load_presets(presets_file)

    if as_json:
        click.echo(catalogue.model_dump_json(indent=2))
        return

    for profile_id, profile in catalogue.profiles.items():
        click.echo(f"{profile_id}  —  {profile.name or profile_id}")

        if profile.caveat:
            click.echo(f"    CAVEAT: {profile.caveat}")

        if profile.environment is None:
            click.echo("    hardware only: supply the location yourself, it will not be invented")
        else:
            site = profile.environment
            click.echo(
                "    site  lat {:g} lon {:g} {:g} m · mu_dark {:g} · k_ext {:g}".format(
                    site.location.latitude_deg, site.location.longitude_deg,
                    site.location.elevation_m, site.mu_dark, site.extinction_coeff,
                )
            )
        if profile.median_seeing_fwhm is not None:
            click.echo(f'    median seeing {profile.median_seeing_fwhm:g}" — reference only, not image FWHM')

        for kind, entries in (("telescopes", profile.telescopes),
                              ("cameras", profile.cameras),
                              ("filters", profile.filters)):
            if entries:
                shown = ", ".join(
                    f"{key}{'*' if index == 0 else ''} ({entry.name})" if entry.name else f"{key}{'*' if index == 0 else ''}"
                    for index, (key, entry) in enumerate(entries.items())
                )
                click.echo(f"    {kind:<11} {shown}")

        if bands:
            for filter_id, entry in profile.filters.items():
                overrides = []
                if entry.environment is not None:
                    for field, value in entry.environment.model_dump().items():
                        if value is not None:
                            overrides.append(f"{field} {value:g}")
                for telescope_id, fragment in (entry.telescope or {}).items():
                    for field, value in fragment.model_dump().items():
                        if value is not None:
                            overrides.append(f"{telescope_id}.{field} {value:g}")
                if overrides:
                    click.echo(f"      {filter_id:<12} overrides  " + " · ".join(overrides))
        click.echo("")

def check_file(catalogue: presets.PresetFile) -> tuple[int, list[str]]:
    """Everything `castor check` verifies about a loaded preset file, or several
    merged by presets.load().

    Returns how many complete configurations were resolved, and one line per
    problem found, as `castor check` prints them. An empty list is a clean file.
    A host that writes its own preset file can call this on it directly rather
    than through the command line.
    """
    problems: list[str] = []
    checked = 0

    for profile_id, profile in catalogue.profiles.items():
        telescope_ids = set(profile.telescopes)

        # An override keyed by a telescope (or, for a pair's throughput, a camera) this
        # profile does not have applies to nothing, and nothing in the file's own shape says so.
        for filter_id, entry in profile.filters.items():
            for telescope_id in (entry.telescope or {}):
                if telescope_id not in telescope_ids and telescope_id not in set(profile.cameras):
                    problems.append(
                        f"{profile_id}: filter {filter_id!r} overrides telescope "
                        f"{telescope_id!r}, which this profile does not list — it applies to nothing"
                    )
            for camera_id in (entry.camera or {}):
                if camera_id not in set(profile.cameras):
                    problems.append(
                        f"{profile_id}: filter {filter_id!r} gives a QE for camera "
                        f"{camera_id!r}, which this profile does not list — it applies to nothing"
                    )

        for telescope_id in (profile.telescopes or {None}):
            for camera_id in (profile.cameras or {None}):
                for filter_id in (profile.filters or {None}):
                    fragment = catalogue.resolve(profile_id, telescope_id, camera_id, filter_id)
                    instrument = fragment.get("instrument", {})
                    if not {"telescope", "camera", "optic_filter"} <= set(instrument):
                        continue                      # incomplete rig; nothing to run
                    checked += 1

                    where = f"{profile_id}/{telescope_id}/{camera_id}/{filter_id}"
                    telescope = instrument["telescope"]
                    if telescope["secondary_mirror_diameter"] >= telescope["primary_mirror_diameter"]:
                        problems.append(f"{where}: secondary is not smaller than the primary")

                    environment = fragment.get("environment")
                    if environment is None:
                        continue
                    if not 15.0 < environment["mu_dark"] < 25.0:
                        problems.append(
                            f"{where}: mu_dark {environment['mu_dark']:g} is outside any real night sky")
                    if not 0.0 <= environment["extinction_coeff"] < 2.0:
                        problems.append(
                            f"{where}: extinction_coeff {environment['extinction_coeff']:g} is not physical")

    return checked, problems

@cli.command(name="check")
@click.option("--presets-file", type=click.Path(path_type=Path), multiple=True, help=PRESETS_FILE_HELP)
@click.option("--provenance", "provenance_file", type=click.Path(path_type=Path),
              help="Also hold every number in the files read to this provenance table, "
                   "JSON of {path: [value, class, note]}.")
def check_presets(presets_file, provenance_file) -> None:
    """Verify a preset file beyond what loading it proves.

    Loading only proves the shapes are right. This runs every combination the file
    offers through the engine and reports what a user would actually get — which is
    where the interesting failures live. A filter that overrides a telescope the
    profile does not list, for instance, loads perfectly and then silently applies
    nothing; the only way to see it is to resolve the combination and look.

    With --provenance, every number in the file must also have a record in that
    table saying where it came from, and every record a number. Given several
    files, one table covers them all; to hold each to its own, check each alone.
    """
    catalogue = _load_presets(presets_file)
    checked, problems = check_file(catalogue)

    held = None
    if provenance_file is not None:
        try:
            table = provenance.load_table(provenance_file)
        except provenance.ProvenanceError as exc:
            raise SystemExit(_fail(exc))
        # The files as written, not the loaded catalogue: a record vouches for the
        # number a file holds, and loading coerces. The same files, merged the same
        # way, so one table covers them all. Profile ids are unique across files, so
        # each path still names one number in one file; and hardware named
        # PROFILE/KEY is borrowed when a configuration is chosen, not copied into a
        # file, so its numbers are walked once, under the profile that owns them.
        profiles = _written_profiles(presets_file)
        held = len(provenance.walk(profiles))
        problems += [str(problem) for problem in provenance.check(profiles, table)]

    click.echo(f"{checked} resolvable configurations checked across {len(catalogue.profiles)} profiles")
    for profile_id, profile in catalogue.profiles.items():
        if profile.caveat:
            click.echo(f"  {profile_id}: carries a caveat — {profile.caveat}")
    if held is not None:
        click.echo(f"{held} values checked against {provenance_file}")
    if problems:
        for problem in problems:
            click.echo(f"  PROBLEM  {problem}", err=True)
        raise SystemExit(EXIT_INPUT)
    click.echo("no problems found")

@cli.command(name="schema")
@click.option("--batch", is_flag=True, help="The time-series contract instead of the single-point one.")
def dump_schema(batch) -> None:
    """Print the JSON Schema of a request, for building one --set at a time."""
    model = schema.BatchObservationRequest if batch else schema.ObservationRequest
    click.echo(json.dumps(model.model_json_schema(), indent=2))

# ==========================================
# Wiring
# ==========================================

def _validate(data: dict, tolerate_extras: bool) -> tuple[schema.ObservationRequest, list[str]]:
    """Validates, optionally dropping fields a request has no room for.

    The web form's SAVE writes a superset of a request on purpose: it keeps every
    branch of every discriminated union so that switching brightness type after a
    load does not find the fields blank, and it carries the batch panel's own state
    besides. Feeding one back is a thing people will reasonably try, so the extras
    are dropped rather than refused — but only for a file the caller pointed at, and
    never silently. A stray --set path stays an error, because there it is a typo.

    The schema decides what is extra; nothing here keeps a second list of the fields
    a request may hold.
    """
    dropped: list[str] = []

    for _ in range(64):
        try:
            return schema.ObservationRequest.model_validate(data), dropped
        except ValidationError as exc:
            extras = [err["loc"] for err in exc.errors() if err["type"] == "extra_forbidden"]
            if not extras or not tolerate_extras:
                raise
            for loc in extras:
                removed = _drop_path(data, loc)
                if removed:
                    dropped.append(removed)

    raise click.ClickException("Gave up pruning the request; it holds more extra fields than expected.")

def _drop_path(data: dict, loc: tuple) -> str | None:
    """Removes one field pydantic rejected.

    A tagged union puts the tag it matched into the error location, and that tag is
    not a key in the data, so components that are not there are walked past rather
    than treated as a miss.
    """
    node: Any = data
    trail: list[str] = []

    for part in loc[:-1]:
        if isinstance(node, dict) and part in node:
            node = node[part]
            trail.append(str(part))

    leaf = loc[-1]
    if isinstance(node, dict) and leaf in node:
        del node[leaf]
        return ".".join(trail + [str(leaf)])
    return None

def _preset_files(presets_file: tuple[Path, ...] | Path | None) -> tuple[Path, ...]:
    """The files --presets-file names or, when it names none, the search path.

    One path or None is still accepted, as before the option could be repeated.
    """
    files = (presets_file,) if isinstance(presets_file, (str, Path)) else tuple(presets_file or ())
    return files or tuple(presets.search_path())

def _load_presets(presets_file: tuple[Path, ...] | Path | None) -> presets.PresetFile:
    """Reads and merges the files _preset_files() names."""
    return _read_presets(presets.load, presets_file)

def _written_profiles(presets_file: tuple[Path, ...] | Path | None) -> dict[str, Any]:
    """The same files' profiles as written, merged as _load_presets() merges them.

    What a provenance record vouches for: presets.document() keeps every number
    exactly as its file spells it, where load() would coerce it.
    """
    return _read_presets(presets.document, presets_file)["profiles"]

def _read_presets(reader: Callable[..., Any], presets_file: tuple[Path, ...] | Path | None) -> Any:
    try:
        return reader(*_preset_files(presets_file))
    except (presets.PresetError, ValidationError) as exc:
        message = _format_errors(exc) if isinstance(exc, ValidationError) else str(exc)
        raise SystemExit(_fail(message))

def _caveat(catalogue: presets.PresetFile, site: str, telescope: str | None,
            camera: str | None, optic_filter: str | None) -> str | None:
    """Every caveat behind the configuration, one per line, or None.

    The site's own reads exactly as it always has. One brought in by hardware named
    from another profile is prefixed with that profile's id, since nothing else on
    screen says where the borrowed numbers came from.
    """
    caveats = catalogue.caveats(site, telescope, camera, optic_filter)
    return "\n".join(
        text if profile_id == site else f"{profile_id}: {text}"
        for profile_id, text in caveats.items()
    ) or None

def _read_request(path: Path) -> dict:
    try:
        raw = sys.stdin.read() if str(path) == "-" else path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SystemExit(_fail(f"Cannot read {path}: {exc}"))

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(_fail(f"{path} is not valid JSON: {exc}"))

    if not isinstance(data, dict):
        raise SystemExit(_fail(f"{path} should hold a request object."))
    return data

def _apply_conventions(data: dict) -> list[tuple[str, Any, str]]:
    """Fills the gaps this tool is allowed to fill, and records every one of them."""
    assumed: list[tuple[str, Any, str]] = []

    if _get_path(data, "environment.observing_time_utc") is MISSING:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        _set_path(data, "environment.observing_time_utc", now.isoformat())
        assumed.append(("environment.observing_time_utc", now.isoformat(),
                        "now — the moon and the airmass both move"))

    for path, value, why in ASSUMPTIONS:
        if _get_path(data, path) is MISSING:
            _set_path(data, path, value)
            assumed.append((path, value, why))

    return assumed

def _fail(message: object) -> int:
    click.echo(f"error: {message}", err=True)
    return EXIT_INPUT

if __name__ == "__main__":
    cli()
