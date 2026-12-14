"""Refit Lulin's per-telescope sky (and, given zero points, throughput) from recent frames.

LOT and SLT share a mountain but not a sky: their stray light differs, and a band's
throughput drifts as mirrors age and cameras change. presets.json keeps what each
telescope measured where it belongs — `telescope.<TEL>` for throughput, `sky.<TEL>`
for the moonless sky, the band's `environment.moon_scale` for moonlight — and this
script recomputes those numbers from the newest calibrated frames, in the order
they depend on each other (validation/QUESTIONS.md 21):

    1. throughput  per telescope and band, from zero points (optional --zp):
                   measured ZP - CASTOR ZP for the same frame -> optical_throughput
    2. dark sky    per telescope and band, moonless frames -> sky.<TEL>.mu_dark,
                   then per camera where a telescope has two -> sky.<CAMERA>.mu_dark
    3. moonlight   per band, both telescopes pooled -> environment.moon_scale

Each step uses the presets as the previous one left them: the sky is measured in
e-, so a throughput change moves it, and the moon is what remains above the dark
sky. Fitting them out of order is how the first pass of question 21 put a u'
throughput error into SLT's u' sky.

    python validation/lulin_recent.py measure <Calibrated_Science> --since 2026-01-01 > sky.jsonl
        (on the machine that holds the frames; read-only; needs astropy and numpy)
    python validation/lulin_recent.py fit sky.jsonl [--months 6] [--zp zp.csv] [--write]
    python validation/lulin_recent.py score sky.jsonl [--since 2026-10-14] [--presets other.json]

The sky drifts: moonless frames were 0.3 mag brighter in 2024-25 than in 2026, so a
fit over every year predicts today's sky worse than one over the last months
(validation/QUESTIONS.md 23). `fit` takes a window: --since/--until bound the nights,
and --months N keeps each camera's own last N months of frames inside them. Per
camera because SLT's cameras take turns on the telescope, and one that has been off
it for half a year still has its last half-year of sky. `score` prints the median
residual per camera and band, moonless and moonlit, for judging a fit on later
nights (fit with --until and --presets on a copy, score with --since).

`measure` takes up to --per-night frames per target, band and night, and records the
sigma-clipped median sky of the central 1024 px with the facts CASTOR needs to
predict it (time, pointing, exposure, gain, BUNIT, camera). `fit` prints every
number it would change, with the frames behind it, and changes presets.json only
with --write; validation/provenance.py then needs the new values and their source
(test_provenance.py says which).

--zp is a CSV with one row per frame: tel (LOT/SLT), band (u g r i z), dzp (measured
minus CASTOR zero point, mag, e.g. from calibration stars). A band's throughput moves
only when --min-zp-frames frames agree on more than --zp-tolerance.
"""
from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import math
import os
import re
import statistics as st
import sys
from datetime import timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRESETS = ROOT / "src" / "castorGUI" / "data" / "presets.json"
BAND = {"u": "Sloan_u", "g": "Sloan_g", "r": "Sloan_r", "i": "Sloan_i", "z": "Sloan_z"}
NAME = re.compile(
    r"Calibrated_(?P<target>.+?)_D(?P<date>\d{4}-\d\d-\d\d)T\d{6}_T\d{6}_(?P<band>[ugriz])p_.*?_"
    r"(?P<tel>LOT|SLT)_(?P<cam>.*?)_bin1_gain(?P<gain>[\d_.]+)_(?P<exp>\d+)sec")


def camera_key(tel: str, cam: str) -> str:
    if tel == "LOT":
        return "Sophia"
    return "SLT_DU934P" if "DU934P" in cam else "SLT_DZ936"


# ---------------------------------------------------------------- measure

def measure(args: argparse.Namespace) -> None:
    import numpy as np
    from astropy.io import fits
    from astropy.stats import sigma_clipped_stats

    count: dict[tuple, int] = {}
    for path in sorted(glob.glob(os.path.join(args.root, "*", "Calibrated_*.fits"))):
        m = NAME.search(os.path.basename(path))
        if not m or m["date"] < args.since:
            continue
        key = (m["target"], m["band"], m["date"], m["tel"])
        if count.get(key, 0) >= args.per_night:
            continue
        count[key] = count.get(key, 0) + 1
        try:
            with fits.open(path, memmap=True) as hdul:
                h, data = hdul[0].header, hdul[0].data
                ny, nx = data.shape
                core = data[ny // 2 - 512:ny // 2 + 512, nx // 2 - 512:nx // 2 + 512].astype(float)
            _, sky, std = sigma_clipped_stats(core, sigma=3, maxiters=5)
            diff = (core[:, 1:] - core[:, :-1]).ravel()
            _, _, dstd = sigma_clipped_stats(diff, sigma=3, maxiters=5)
            record = dict(
                file=os.path.basename(path), target=m["target"], band=m["band"], tel=m["tel"],
                cam=camera_key(m["tel"], m["cam"]), gain=float(m["gain"].replace("_", ".")),
                exptime=float(h.get("EXPTIME") or m["exp"]), date=h.get("DATE-OBS"),
                ra=h.get("CRVAL1"), dec=h.get("CRVAL2"), bunit=h.get("BUNIT"),
                sky=float(sky), pix_std=float(dstd / np.sqrt(2)))
        except Exception as exc:                      # a damaged frame is skipped, and said so
            record = dict(file=os.path.basename(path), error=str(exc))
        print(json.dumps(record), flush=True)


# ---------------------------------------------------------------- fit

def _nl(mu: float) -> float:
    return 34.08 * 10.0 ** (0.4 * (22.5 - mu))


def _frames(path: str) -> list[dict]:
    out = []
    for line in open(path):
        rec = json.loads(line)
        if "crval" in rec and rec.get("crval") and rec["crval"][0] is not None:   # older measure output
            rec["ra"], rec["dec"] = rec["crval"]
        if "error" in rec or rec.get("ra") is None or not rec.get("date") or rec.get("band") not in BAND:
            continue
        if rec["cam"] not in ("Sophia", "SLT_DZ936", "SLT_DU934P"):
            rec["cam"] = camera_key(rec["tel"], rec["cam"])
        out.append(rec)
    return out


def _months_before(day: str, months: int) -> str:
    y, m = int(day[:4]), int(day[5:7]) - months
    while m <= 0:
        y, m = y - 1, m + 12
    return f"{y:04d}-{m:02d}-{min(int(day[8:10]), 28):02d}"


def _window(frames: list[dict], since: str | None, until: str | None, months: int | None) -> list[dict]:
    """Frames from `since` up to (not including) `until`; with `months`, each camera's own
    last `months` months of those."""
    out = [r for r in frames if (not since or r["date"][:10] >= since) and (not until or r["date"][:10] < until)]
    if not months:
        return out
    last: dict[str, str] = {}
    for r in out:
        last[r["cam"]] = max(last.get(r["cam"], ""), r["date"][:10])
    return [r for r in out if r["date"][:10] >= _months_before(last[r["cam"]], months)]


def _evaluate(doc: dict, frames: list[dict]) -> list[dict]:
    """Per frame: the measured sky in nanolamberts as CASTOR's throughput sees it,
    CASTOR's dark (mu_dark + zodiacal) and unscaled KS91 parts, and the geometry."""
    sys.path.insert(0, str(ROOT / "src"))
    import astropy.units as u
    from astropy.time import Time
    from castor import moon, schema
    from castor.calculator import run_calculation
    from castorCLI import presets
    from castorCLI.main import ASSUMPTIONS

    catalogue = presets.PresetFile.model_validate(doc)
    out = []
    for rec in frames:
        frag = catalogue.resolve("lulin", rec["tel"], rec["cam"], BAND[rec["band"]])
        env = frag["environment"]
        mid = Time(rec["date"], format="isot", scale="utc") + rec["exptime"] / 2 * u.s
        req = dict(frag)
        req["target"] = {"ra": float(rec["ra"]), "dec": float(rec["dec"]), "morphology": {"type": "point"},
                         "sed": {"type": "flat"}, "brightness": {"type": "ab_mag", "target_mag": 18.0}}
        req["environment"] = {**env, "total_fwhm": 2.5, "auto_calc_background": True,
                              "observing_time_utc": mid.to_datetime(timezone=timezone.utc).isoformat()}
        req["options"] = {"type": "solve_snr", "single_exp_time": rec["exptime"], "num_exposures": 1}
        for dotted, value, _ in ASSUMPTIONS:
            node = req
            *parts, last = dotted.split(".")
            for part in parts:
                node = node.setdefault(part, {})
            node.setdefault(last, value)
        res = run_calculation(schema.ObservationRequest.model_validate(req))
        gain = 1.0 if str(rec.get("bunit") or "").lower().startswith("electron") else rec["gain"]
        sky_e = rec["sky"] * gain / rec["exptime"]
        if sky_e <= 0 or res.budget.sky_count_rate <= 0:
            continue
        loc = env["location"]
        alpha, rho, zm, zt = moon.get_moon_and_target_geometry(
            float(rec["ra"]), float(rec["dec"]), mid.isot, loc["longitude_deg"], loc["latitude_deg"], loc["elevation_m"])
        k_moon = env.get("moon_extinction_coeff") or env["extinction_coeff"]
        moon_up = float(zm) < 90.0
        horizon = moon.van_rhijn_factor(float(zt), env["extinction_coeff"], env.get("van_rhijn_share"))
        out.append(dict(
            tel=rec["tel"], cam=rec["cam"], band=rec["band"], date=rec["date"][:10],
            measured=_nl(res.diagnostics.sky_surface_brightness) * sky_e / res.budget.sky_count_rate,
            dark=_nl(moon.apply_zodiacal_baseline(env["mu_dark"], float(rec["ra"]), float(rec["dec"]),
                                                  env.get("zodiacal_share"), horizon)),
            moon_scale=env.get("moon_scale", 1.0),
            ks=float(moon.krisciunas_schaefer_1991(alpha, rho, zm, zt, k_ext_v=k_moon)) if moon_up else 0.0,
            moon_up=moon_up, sun_alt=res.ephemeris.sun_elevation_deg, mu_dark=env["mu_dark"]))
    return out


def _scale_to_zero_median(rows: list[dict], dark_scale: dict) -> float:
    """The moon multiple that leaves the median moonlit residual at zero."""
    def residual(s: float) -> float:
        return st.median(-2.5 * math.log10(r["measured"] / (dark_scale[r["cam"]] * r["dark"] + s * r["ks"]))
                         for r in rows)
    lo, hi = 0.0, 20.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if residual(mid) > 0 else (mid, hi)
    return (lo + hi) / 2


def _presets_path(args: argparse.Namespace) -> Path:
    return Path(args.presets) if getattr(args, "presets", None) else PRESETS


def _implied_mu(rows: list[dict]) -> float:
    """The mu_dark that leaves these frames' median moonless residual at zero."""
    return st.median(r["mu_dark"] - 2.5 * math.log10(r["measured"] / r["dark"]) for r in rows)


def _set_sky(f: dict, key: str, want: float | None, changes: list[str], band: str, base: float) -> None:
    """Write or remove one sky.<key>.mu_dark override, recording the change."""
    own = (f.get("sky") or {}).get(key, {})
    if want is not None and own.get("mu_dark") != want:
        changes.append(f"{BAND[band]}.sky.{key}.mu_dark {own.get('mu_dark', base)} -> {want}")
        f.setdefault("sky", {}).setdefault(key, {})["mu_dark"] = want
    elif want is None and "mu_dark" in own:
        old = own.pop("mu_dark")
        if not own:
            del f["sky"][key]
        if not f["sky"]:
            del f["sky"]
        changes.append(f"{BAND[band]}.sky.{key}.mu_dark {old} -> removed ({base})")


def fit(args: argparse.Namespace) -> None:
    path = _presets_path(args)
    doc = json.loads(path.read_text())
    lulin = doc["profiles"]["lulin"]
    frames = _window(_frames(args.sky), args.since, args.until, args.months)
    span = (min(r["date"] for r in frames)[:10], max(r["date"] for r in frames)[:10]) if frames else ("-", "-")
    print(f"{len(frames)} frames in the window, {span[0]} .. {span[1]}"
          + "".join(f"; {cam} {min(r['date'] for r in frames if r['cam'] == cam)[:10]}.."
                    for cam in sorted({r['cam'] for r in frames})))
    changes: list[str] = []

    # 1. throughput, per telescope and band, from zero points
    if args.zp:
        byband = collections.defaultdict(list)
        for row in csv.DictReader(open(args.zp)):
            if row.get("band") in BAND and row.get("dzp") not in ("", None):
                byband[(row["tel"], row["band"])].append(float(row["dzp"]))
        print("1. throughput (measured - CASTOR zero point)")
        for (tel, band), dz in sorted(byband.items()):
            med = st.median(dz)
            entry = lulin["filters"][BAND[band]].setdefault("telescope", {}).setdefault(tel, {})
            old = entry.get("optical_throughput") or lulin["telescopes"][tel]["telescope"]["optical_throughput"]
            move = len(dz) >= args.min_zp_frames and abs(med) > args.zp_tolerance
            new = round(old * 10 ** (0.4 * med), 3)
            print(f"   {tel} {band}': {len(dz):3d} frames, median {med:+.3f} mag -> "
                  + (f"optical_throughput {old} -> {new}" if move else "kept"))
            if move:
                entry["optical_throughput"] = new
                changes.append(f"{BAND[band]}.telescope.{tel}.optical_throughput {old} -> {new}")

    rows = _evaluate(doc, frames)
    night = [r for r in rows if r["sun_alt"] < -18]

    # 2. moonless sky, per telescope and band, then per camera on a telescope with two
    print("2. moonless sky (sky.<TEL>.mu_dark, sky.<CAMERA>.mu_dark)")
    implied: dict[tuple, float] = {}
    for tel in ("LOT", "SLT"):
        for band in BAND:
            dark = [r for r in night if r["tel"] == tel and r["band"] == band and not r["moon_up"]]
            f = lulin["filters"][BAND[band]]
            base = f.get("environment", {}).get("mu_dark", lulin["environment"]["mu_dark"])
            if len(dark) < args.min_frames:
                print(f"   {tel} {band}': {len(dark)} moonless frames, kept")
                continue
            old = st.median(r["mu_dark"] for r in dark)
            new = round(_implied_mu(dark), 2)
            # A telescope keeps its own sky only where it differs from the band's by more
            # than the noise of a median over nights; inside that, the band's measured
            # value stands and an override would only be a second copy of it.
            want = new if abs(new - base) >= args.sky_tolerance else None
            print(f"   {tel} {band}': {len(dark):4d} moonless frames, mu_dark {old} -> {new}"
                  + ("" if want is not None else f" (within {args.sky_tolerance} of the band's {base}: band value)"))
            _set_sky(f, tel, want, changes, band, base)
            tel_mu = new if want is not None else base
            cams = sorted({r["cam"] for r in dark})
            for cam in cams:
                mine = [r for r in dark if r["cam"] == cam]
                if len(cams) < 2 or len(mine) < args.min_frames:
                    if (f.get("sky") or {}).get(cam):
                        print(f"     {cam}: {len(mine)} moonless frames, kept")
                    continue
                cam_new = round(_implied_mu(mine), 2)
                # A camera's own sky only where it differs from its telescope's by more
                # than the night-to-night spread of a camera's median; inside that the
                # telescope's value stands for both.
                cam_want = cam_new if abs(cam_new - tel_mu) >= args.camera_tolerance else None
                print(f"     {cam}: {len(mine):4d} moonless frames, mu_dark {cam_new}"
                      + ("" if cam_want is not None else f" (within {args.camera_tolerance} of the telescope's {tel_mu})"))
                _set_sky(f, cam, cam_want, changes, band, tel_mu)

    # Re-evaluate under the new dark sky: the moon is what remains above it.
    rows = _evaluate(doc, frames)
    night = [r for r in rows if r["sun_alt"] < -18]
    dark_scale = {cam: 1.0 for cam in {r["cam"] for r in night}}

    # 3. moonlight, per band, both telescopes
    print("3. moonlight (environment.moon_scale)")
    for band in BAND:
        lit = [r for r in night if r["band"] == band and r["moon_up"]]
        env = lulin["filters"][BAND[band]].setdefault("environment", {})
        if len(lit) < args.min_frames or args.keep_moon:
            print(f"   {band}': {len(lit)} moonlit frames, kept")
            continue
        old = env.get("moon_scale", 1.0)
        s_unit = _scale_to_zero_median(lit, dark_scale)
        new = round(s_unit, 2)                      # ks is unscaled KS91, so this is the whole multiple
        spread = st.median(abs(-2.5 * math.log10(r["measured"] / (r["dark"] + s_unit * r["ks"]))) for r in lit)
        print(f"   {band}': {len(lit):4d} moonlit frames, moon_scale {old} -> {new} (typical |residual| {spread:.2f} mag)")
        if abs(new - old) >= 0.05:
            env["moon_scale"] = new
            changes.append(f"{BAND[band]}.environment.moon_scale {old} -> {new}")

    print(f"\n{len(changes)} change(s)" + (":" if changes else "."))
    for c in changes:
        print("  ", c)
    if args.write and changes:
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        print(f"written to {path}; add each value's source to validation/provenance.py")


def residuals(doc: dict, frames: list[dict]) -> list[dict]:
    """Each night frame's measured minus predicted sky, mag (negative = brighter than predicted)."""
    out = []
    for r in _evaluate(doc, frames):
        if r["sun_alt"] < -18:
            r["residual"] = -2.5 * math.log10(r["measured"] / (r["dark"] + r["moon_scale"] * r["ks"]))
            out.append(r)
    return out


def score(args: argparse.Namespace) -> None:
    doc = json.loads(_presets_path(args).read_text())
    rows = residuals(doc, _window(_frames(args.sky), args.since, args.until, None))
    print("camera      band  moonless: n median |res|   moonlit: n median |res|")
    groups = sorted({(r["cam"], r["band"]) for r in rows}) + [("all", "-")]
    for cam, band in groups:
        line = f"{cam:11s} {band:4s}"
        for lit in (False, True):
            v = [r["residual"] for r in rows if (cam == "all" or (r["cam"], r["band"]) == (cam, band))
                 and r["moon_up"] == lit and abs(r["residual"]) < 3]
            line += (f"  {len(v):5d} {st.median(v):+.3f} {st.median(abs(x) for x in v):.3f}" if v
                     else "      -      -     -")
        print(line)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("measure", help="sky of each calibrated frame, as JSON lines on stdout")
    m.add_argument("root", help="Calibrated_Science folder (one sub-folder per target)")
    m.add_argument("--since", default="2026-01-01", help="first night, YYYY-MM-DD")
    m.add_argument("--per-night", type=int, default=2, help="frames per target, band and night")
    m.set_defaults(run=measure)
    f = sub.add_parser("fit", help="refit throughput, moonless sky and moonlight")
    f.add_argument("sky", help="JSON lines from measure")
    for p in (f,):
        p.add_argument("--months", type=int, help="each camera's own last N months of frames in the window")
        p.add_argument("--camera-tolerance", type=float, default=0.1,
                       help="mag a camera's sky must differ from its telescope's to keep its own")
        p.add_argument("--keep-moon", action="store_true", help="leave moon_scale as it is")
    f.add_argument("--zp", help="CSV of per-frame zero-point offsets: tel, band, dzp")
    f.add_argument("--min-frames", type=int, default=20, help="frames a sky number needs")
    f.add_argument("--sky-tolerance", type=float, default=0.05, help="mag a telescope's sky must differ from the band's to keep its own")
    f.add_argument("--min-zp-frames", type=int, default=5, help="frames a throughput change needs")
    f.add_argument("--zp-tolerance", type=float, default=0.15, help="mag a throughput change must exceed")
    f.add_argument("--write", action="store_true", help="write the changes into presets.json")
    f.set_defaults(run=fit)
    sc = sub.add_parser("score", help="median sky residual per camera and band, moonless and moonlit")
    sc.add_argument("sky", help="JSON lines from measure")
    sc.set_defaults(run=score)
    for p in (f, sc):
        p.add_argument("--since", help="first night, YYYY-MM-DD")
        p.add_argument("--until", help="first night left out, YYYY-MM-DD")
        p.add_argument("--presets", help="preset file to read (and with --write, write); default the shipped one")
    args = parser.parse_args(argv)
    args.run(args)


if __name__ == "__main__":
    main()
