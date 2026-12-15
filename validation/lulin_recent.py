"""Refit Lulin's per-telescope sky (and, given zero points, throughput) from recent frames.

LOT and SLT share a mountain but not a sky: their stray light differs, and a band's
throughput drifts as mirrors age and cameras change. presets.json keeps what each
telescope measured where it belongs — `telescope.<TEL>` for throughput, `sky.<TEL>`
for the moonless sky, the band's `environment.moon_scale` for moonlight — and this
script recomputes those numbers from the newest calibrated frames, in the order
they depend on each other (validation/QUESTIONS.md 21):

    1. throughput  per telescope (and camera) and band, from zero points (optional --zp):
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
    python validation/lulin_recent.py zp <Calibrated_Science> --catalogs ps1/ > zp.jsonl
    python validation/lulin_recent.py fit sky.jsonl [--months 6] [--zp zp.jsonl] [--write]
    python validation/lulin_recent.py score sky.jsonl [--since 2026-10-14] [--presets other.json]

The sky drifts: moonless frames were 0.3 mag brighter in 2024-25 than in 2026. Even
so, judged on time-ordered night splits a fit over every year predicts later nights'
sky better than one over the last 6 or 12 months, because a short window trades the
drift for the season (validation/QUESTIONS.md 23 and 24). The throughput is the
other way round: DU934P's zero point rose ~0.1 mag a year, and each camera's last 12
months win. `fit` takes a window: --since/--until bound the nights,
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

`zp` measures each frame's zero point from Pan-STARRS DR2 stars (aperture photometry,
3 FWHM; catalogues fetched beforehand, one CSV per catalog_cell(), since the machine
holding the frames need not reach MAST), and `fit --zp` takes its output: per camera and
band, the median over nights of each night's median offset from CASTOR's typical-night
zero point, over that camera's last --zp-months months. The telescope's throughput comes
from its most recent camera; another camera keeps its own (`telescope.<CAMERA>`) only
where it differs by more than --zp-tolerance (QUESTIONS.md 24). u' has no PS1 magnitude.
Frames at gain 2.0 are skipped (BAD_GAINS) and DZ936 frames labelled 1.088 e-/ADU are
read as 0.95 (TRUE_GAIN): their photon transfer and zero points say so.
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


# ---------------------------------------------------------------- zero points

PS1_BAND = {"g": "gMeanPSFMag", "r": "rMeanPSFMag", "i": "iMeanPSFMag", "z": "zMeanPSFMag"}


def catalog_cell(ra: float, dec: float, step: float = 0.25) -> str:
    """Name of the reference-catalogue tile a pointing falls in: tiles step deg apart,
    each fetched as a 0.42 deg cone (a DZ936 frame's half-diagonal is 0.32 deg)."""
    d = round(dec / step) * step
    c = max(math.cos(math.radians(d)), 0.05)
    return f"{round(ra * c / step) * step / c:.4f}_{d:+.3f}"


def _aperture_sum(data, x, y, r):
    """Sum inside a circle of radius r px, edge pixels weighted by the part inside (to 1 px)."""
    import numpy as np
    x0, x1, y0, y1 = int(x - r - 2), int(x + r + 3), int(y - r - 2), int(y + r + 3)
    cut = data[y0:y1, x0:x1]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    w = np.clip(r + 0.5 - np.hypot(xx - x, yy - y), 0.0, 1.0)
    return float((cut * w).sum()), float(w.sum())


def zero_point(args: argparse.Namespace) -> None:
    """Each frame's zero point (AB mag of 1 e-/s above nothing: no extinction removed) from
    aperture photometry of Pan-STARRS DR2 stars, as JSON lines on stdout. Read-only.

    Stars: PS1 PSF magnitude 12-19 in the band, >= 5 detections, no catalogue neighbour within
    4 FWHM brighter than 2.5 mag fainter than itself, peak < 45,000 ADU. Flux in a circle of
    radius 3 FWHM (FWHM from each frame's bright stars) less the median of an annulus at 5-8
    FWHM; 2 and 4 FWHM are kept too, as the curve of growth. Pixels -> e- as `measure` does:
    the header/filename gain for BUNIT adu, 1 for BUNIT electron. u' has no PS1 magnitude."""
    import numpy as np
    from astropy.io import fits
    from astropy.stats import sigma_clipped_stats
    from astropy.wcs import WCS, FITSFixedWarning
    import warnings
    warnings.simplefilter("ignore", FITSFixedWarning)

    cats: dict[str, object] = {}

    def catalog(cell):
        if cell not in cats:
            path = os.path.join(args.catalogs, cell + ".csv")
            cats[cell] = None
            if os.path.exists(path):
                rows = list(csv.DictReader(open(path)))
                if rows:
                    cols = ["raMean", "decMean"] + list(PS1_BAND.values())
                    arr = np.array([[float(r[c]) if r[c] not in ("", "-999", "-999.0") else np.nan for c in cols]
                                    for r in rows])
                    cats[cell] = arr
        return cats[cell]

    paths = sorted(glob.glob(os.path.join(args.root, "*", "Calibrated_*.fits")))
    for path in paths:
        m = NAME.search(os.path.basename(path))
        if not m or m["band"] not in PS1_BAND or m["date"] < args.since:
            continue
        rec = dict(file=os.path.basename(path), target=m["target"], band=m["band"], tel=m["tel"],
                   cam=camera_key(m["tel"], m["cam"]), gain=float(m["gain"].replace("_", ".")))
        try:
            with fits.open(path, memmap=True) as hdul:
                h = hdul[0].header
                data = hdul[0].data.astype(float)
            ra, dec = float(h["CRVAL1"]), float(h["CRVAL2"])
            cat = catalog(catalog_cell(ra, dec))
            rec.update(exptime=float(h.get("EXPTIME") or m["exp"]), date=h.get("DATE-OBS"), ra=ra, dec=dec,
                       bunit=h.get("BUNIT"), airmass=h.get("AIRMASS"))
            if cat is None:
                rec["error"] = "no catalogue"
                print(json.dumps(rec), flush=True)
                continue
            rec["bunit"] = h.get("BUNIT")
            gain = electrons_per_unit(rec)
            # 45,000 ADU, in whatever unit the pixels are stored in
            sat = 45000.0 * (rec["gain"] if str(h.get("BUNIT") or "").lower().startswith("electron") else 1.0)
            w = WCS(h)
            scale = float(np.sqrt(abs(np.linalg.det(w.pixel_scale_matrix))) * 3600)
            mag = cat[:, 2 + list(PS1_BAND).index(m["band"])]
            ok = np.isfinite(mag) & (mag > 12) & (mag < 19)
            x, y = w.all_world2pix(cat[:, 0], cat[:, 1], 0)
            ny, nx = data.shape
            ok &= (x > 40) & (x < nx - 41) & (y > 40) & (y < ny - 41)
            idx = np.where(ok)[0]
            _, sky0, _ = sigma_clipped_stats(data[::4, ::4], sigma=3, maxiters=3)
            # FWHM from the brightest unsaturated stars: refine centroid, then F / peak
            fw = []
            cen = {}
            for i in idx[np.argsort(mag[idx])][:150]:
                xi, yi = x[i], y[i]
                for _ in range(3):
                    x0, y0 = int(round(xi)), int(round(yi))
                    box = data[y0 - 4:y0 + 5, x0 - 4:x0 + 5] - sky0
                    if box.shape != (9, 9) or box.sum() <= 0:
                        break
                    b = np.clip(box, 0, None)
                    yy, xx = np.mgrid[-4:5, -4:5]
                    xi, yi = x0 + (b * xx).sum() / b.sum(), y0 + (b * yy).sum() / b.sum()
                else:
                    if np.hypot(xi - x[i], yi - y[i]) < 6:
                        cen[i] = (xi, yi)
                        peak = data[int(round(yi)) - 1:int(round(yi)) + 2, int(round(xi)) - 1:int(round(xi)) + 2].max()
                        f, _ = _aperture_sum(data - sky0, xi, yi, 8.0)
                        if peak < sat and peak - sky0 > 50 * max(np.sqrt(abs(sky0)), 1) and f > 0:
                            fw.append(2.3548 * np.sqrt(f / (2 * np.pi * (peak - sky0))))
            if len(fw) < 5:
                rec["error"] = f"{len(fw)} stars for FWHM"
                print(json.dumps(rec), flush=True)
                continue
            fwhm = float(np.median(fw))
            # neighbours (catalogue, any band magnitude available) for isolation
            ref = cat[:, 2 + list(PS1_BAND).index(m["band"])]
            zps, cog24, cog34 = [], [], []
            for i in idx:
                if i not in cen:
                    xi, yi = x[i], y[i]
                    x0, y0 = int(round(xi)), int(round(yi))
                    box = np.clip(data[y0 - 4:y0 + 5, x0 - 4:x0 + 5] - sky0, 0, None)
                    if box.shape != (9, 9) or box.sum() <= 0:
                        continue
                    yy, xx = np.mgrid[-4:5, -4:5]
                    xi, yi = x0 + (box * xx).sum() / box.sum(), y0 + (box * yy).sum() / box.sum()
                    if np.hypot(xi - x[i], yi - y[i]) > 3:
                        continue
                else:
                    xi, yi = cen[i]
                if not (8 * fwhm < xi < nx - 8 * fwhm - 1 and 8 * fwhm < yi < ny - 8 * fwhm - 1):
                    continue
                d = np.hypot(x - x[i], y - y[i])
                near = (d > 0.5) & (d < 8 * fwhm) & (np.nan_to_num(ref, nan=99) < mag[i] + 2.5)
                if near.any():
                    continue
                if data[int(yi) - 2:int(yi) + 3, int(xi) - 2:int(xi) + 3].max() >= sat:
                    continue
                x0, y0, r8 = int(xi), int(yi), int(8 * fwhm) + 2
                if not (r8 <= x0 < nx - r8 - 1 and r8 <= y0 < ny - r8 - 1):
                    continue
                cut = data[y0 - r8:y0 + r8 + 1, x0 - r8:x0 + r8 + 1]
                yy, xx = np.mgrid[y0 - r8:y0 + r8 + 1, x0 - r8:x0 + r8 + 1]
                rr = np.hypot(xx - xi, yy - yi)
                ann = cut[(rr > 5 * fwhm) & (rr < 8 * fwhm)]
                if ann.size < 50:
                    continue
                _, bg, bgs = sigma_clipped_stats(ann, sigma=3, maxiters=3)
                fl = {}
                for k in (2, 3, 4):
                    s, a = _aperture_sum(data, xi, yi, k * fwhm)
                    fl[k] = s - bg * a
                if fl[3] <= 0:
                    continue
                noise = np.sqrt(max(fl[3], 0) / gain + np.pi * (3 * fwhm) ** 2 * bgs ** 2)
                if fl[3] / noise < 30:
                    continue
                zps.append(mag[i] + 2.5 * np.log10(fl[3] * gain / rec["exptime"]))
                if fl[4] > 0:
                    cog24.append(fl[2] / fl[4]); cog34.append(fl[3] / fl[4])
            if len(zps) < 5:
                rec.update(error=f"{len(zps)} stars", fwhm=fwhm * scale)
                print(json.dumps(rec), flush=True)
                continue
            z = np.array(zps)
            _, med, sd = sigma_clipped_stats(z, sigma=3, maxiters=5)
            rec.update(zp=float(med), zp_std=float(sd), n=len(zps), fwhm=fwhm * scale, scale=scale,
                       cog_2_4=float(np.median(cog24)) if cog24 else None,
                       cog_3_4=float(np.median(cog34)) if cog34 else None, sky_adu=float(sky0))
        except Exception as exc:                      # a damaged frame is skipped, and said so
            rec["error"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(rec), flush=True)


# ---------------------------------------------------------------- throughput

def _night(date: str) -> str:
    """The local night a UT time belongs to (Lulin, UT+8): the evening's date."""
    from datetime import datetime, timedelta
    return (datetime.fromisoformat(date[:19]) + timedelta(hours=8 - 12)).strftime("%Y-%m-%d")


def predicted_zp(catalogue, rec: dict) -> float:
    """CASTOR's zero point for a frame on a typical night: AB mag of 1 e-/s of a star's whole
    flux, through the frame's airmass and the preset transparency."""
    sys.path.insert(0, str(ROOT / "src"))
    from castor import physics
    frag = catalogue.resolve("lulin", rec["tel"], rec["cam"], BAND[rec["band"]])
    inst, env = frag["instrument"], frag["environment"]
    tel, cam, fil = inst["telescope"], inst["camera"], inst["optic_filter"]
    area = physics.calculate_effective_area(tel["primary_mirror_diameter"], tel["secondary_mirror_diameter"])
    t_sys = physics.calculate_total_throughput(tel["optical_throughput"], fil["filter_transmission"],
                                               cam["quantum_efficiency"])
    rate = physics.calculate_point_source_rate(
        physics.convert_ab_to_wavelength_flux(0.0, fil["central_wavelength"]), env["extinction_coeff"],
        float(rec["airmass"]), fil["filter_bandwidth"], area,
        physics.calculate_photon_energy(fil["central_wavelength"]), t_sys, 1.0)
    return 2.5 * math.log10(float(rate) * (env.get("transparency") or 1.0))


def zero_points(path: str) -> list[dict]:
    """Usable frames from `zp`: >= 10 stars agreeing to 0.15 mag, airmass 1-3, gains as `_frames`."""
    out = []
    for line in open(path):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("zp") is None or rec.get("gain") in BAD_GAINS or rec.get("airmass") in (None, ""):
            continue
        if rec["n"] < 10 or rec["zp_std"] >= 0.15 or not 1.0 <= float(rec["airmass"]) < 3.0:
            continue
        # `zp` converts with the named gain; put the true one in (TRUE_GAIN).
        rec["zp"] += 2.5 * math.log10(TRUE_GAIN.get((rec["cam"], rec["gain"]), rec["gain"]) / rec["gain"])
        rec["night"] = _night(rec["date"])
        out.append(rec)
    return out


def _fit_throughput(args: argparse.Namespace, doc: dict, changes: list[str]) -> None:
    """optical_throughput per telescope and band, and per camera where a camera's own differs.

    Per camera and band: the median over nights of each night's median (measured - CASTOR
    zero point), over that camera's own last --zp-months months (QUESTIONS.md 24: DU934P read
    0.25 mag lower in 2024 than in 2025-26, so a fit over every year misses today's). The
    telescope's value comes from its most recently used camera; another camera gets its own
    `telescope.<CAMERA>` only where it differs from that by more than --zp-tolerance."""
    from castorCLI import presets
    lulin = doc["profiles"]["lulin"]
    catalogue = presets.PresetFile.model_validate(doc)
    recs = zero_points(args.zp)
    if args.until:
        recs = [r for r in recs if r["night"] < args.until]
    if args.since:
        recs = [r for r in recs if r["night"] >= args.since]
    print(f"1. throughput (measured - CASTOR typical-night zero point), {len(recs)} frames")
    offsets: dict[tuple, tuple] = {}
    last: dict[str, str] = {}
    for r in recs:
        last[r["cam"]] = max(last.get(r["cam"], ""), r["night"])
    for cam, band in sorted({(r["cam"], r["band"]) for r in recs}):
        mine = [r for r in recs if r["cam"] == cam and r["band"] == band
                and (not args.zp_months or r["night"] >= _months_before(last[cam], args.zp_months))]
        nights = collections.defaultdict(list)
        for r in mine:
            nights[r["night"]].append(r["zp"] - predicted_zp(catalogue, r))
        if len(nights) < args.min_zp_nights:
            print(f"   {cam} {band}': {len(nights)} nights, kept")
            continue
        per_night = sorted(st.median(v) for v in nights.values())
        offsets[(cam, band)] = (st.median(per_night), len(nights), len(mine))
    for tel, cams in (("LOT", ["Sophia"]), ("SLT", ["SLT_DZ936", "SLT_DU934P"])):
        cams = sorted((c for c in cams if c in last), key=lambda c: last[c], reverse=True)
        for band in BAND:
            f = lulin["filters"][BAND[band]]
            keyed = f.setdefault("telescope", {})
            own = keyed.get(tel, {}).get("optical_throughput") or lulin["telescopes"][tel]["telescope"]["optical_throughput"]
            lead = next((c for c in cams if (c, band) in offsets), None)
            if lead is None:
                continue
            med, n_nights, n_frames = offsets[(lead, band)]
            new_tel = round(own * 10 ** (0.4 * med), 3)
            print(f"   {tel} {band}' from {lead}: {n_nights} nights / {n_frames} frames, median {med:+.3f} mag -> "
                  f"optical_throughput {own} -> {new_tel}")
            if new_tel != own:
                keyed.setdefault(tel, {})["optical_throughput"] = new_tel
                changes.append(f"{BAND[band]}.telescope.{tel}.optical_throughput {own} -> {new_tel}")
            for cam in cams:
                if cam == lead:
                    continue
                cur = keyed.get(cam, {}).get("optical_throughput", own)
                if (cam, band) not in offsets:
                    print(f"     {cam}: too few nights, kept {cur}")
                    continue
                cmed, cn, cf = offsets[(cam, band)]
                cam_new = round(cur * 10 ** (0.4 * cmed), 3)
                differs = abs(2.5 * math.log10(cam_new / new_tel)) > args.zp_tolerance
                print(f"     {cam}: {cn} nights / {cf} frames, median {cmed:+.3f} mag -> {cam_new}"
                      + ("" if differs else f" (within {args.zp_tolerance} of the telescope's {new_tel})"))
                if differs and keyed.get(cam, {}).get("optical_throughput") != cam_new:
                    keyed.setdefault(cam, {})["optical_throughput"] = cam_new
                    changes.append(f"{BAND[band]}.telescope.{cam}.optical_throughput {cur} -> {cam_new}")
                elif not differs and cam in keyed:
                    del keyed[cam]
                    changes.append(f"{BAND[band]}.telescope.{cam} removed (telescope's {new_tel})")


# ---------------------------------------------------------------- fit

def _nl(mu: float) -> float:
    return 34.08 * 10.0 ** (0.4 * (22.5 - mu))


#: Frames whose name says gain 2 are not in electrons at 2 e-/ADU. Their pixel noise against their sky
#: (photon transfer, 1,280 frames) gives 1.0 e-/ADU where BUNIT says adu and 0.5 where it says electron,
#: so in either unit they read ~1.85x the electrons they hold: sky 0.4-0.6 mag and zero point 0.7 mag too
#: bright on the same nights (2024-03/04 on both telescopes, DU934P 2026-05/09). Calibration copies made
#: with the wrong gain, not sky or throughput, so every fit leaves them out (QUESTIONS.md 24).
BAD_GAINS = (2.0,)


#: Frames that carry another camera's gain. The DZ936 runs at 0.95 e-/ADU (2026 headers: SATURATE 62258.2 =
#: 65535 x 0.95), but its frames from 2025-12 to 2026-11-06 were reduced with the DU934P's 1.088: their
#: pixel noise against their sky gives the same e-/ADU as the 0.95 frames, and the zero point steps down
#: 0.12-0.15 mag between 2026-11-06 (1.088) and 11-07 (0.95) on the same camera and fields; 1.088/0.95 is
#: 0.147 mag. Pixels of such a frame hold (true gain / named gain) of the electrons the name implies,
#: whether BUNIT says adu or electron (QUESTIONS.md 24).
TRUE_GAIN = {("SLT_DZ936", 1.088): 0.95}


def electrons_per_unit(rec: dict) -> float:
    """e- per stored pixel unit: the gain for BUNIT adu, 1 for BUNIT electron, corrected by TRUE_GAIN."""
    named = rec["gain"]
    true = TRUE_GAIN.get((rec["cam"], named), named)
    if str(rec.get("bunit") or "").lower().startswith("electron"):
        return true / named
    return true


def _frames(path: str) -> list[dict]:
    out = []
    for line in open(path):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:                  # a line cut short when a run was stopped
            continue
        if rec.get("gain") in BAD_GAINS:
            continue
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
        sky_e = rec["sky"] * electrons_per_unit(rec) / rec["exptime"]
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

    # 1. throughput, per camera and band, from zero points
    if args.zp:
        _fit_throughput(args, doc, changes)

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
    z = sub.add_parser("zp", help="zero point of each calibrated frame from Pan-STARRS stars, JSON lines on stdout")
    z.add_argument("root", help="Calibrated_Science folder (one sub-folder per target)")
    z.add_argument("--catalogs", required=True, help="folder of PS1 DR2 CSVs, one per catalog_cell()")
    z.add_argument("--since", default="2017-01-01", help="first night, YYYY-MM-DD")
    z.set_defaults(run=zero_point)
    f = sub.add_parser("fit", help="refit throughput, moonless sky and moonlight")
    f.add_argument("sky", help="JSON lines from measure")
    for p in (f,):
        p.add_argument("--months", type=int, help="each camera's own last N months of frames in the window")
        p.add_argument("--camera-tolerance", type=float, default=0.1,
                       help="mag a camera's sky must differ from its telescope's to keep its own")
        p.add_argument("--keep-moon", action="store_true", help="leave moon_scale as it is")
    f.add_argument("--zp", help="JSON lines from `zp`: each frame's measured zero point")
    f.add_argument("--min-frames", type=int, default=20, help="frames a sky number needs")
    f.add_argument("--sky-tolerance", type=float, default=0.05, help="mag a telescope's sky must differ from the band's to keep its own")
    f.add_argument("--min-zp-nights", type=int, default=5, help="nights a throughput number needs")
    f.add_argument("--zp-months", type=int, default=12, help="each camera's own last N months of zero points (0: all)")
    f.add_argument("--zp-tolerance", type=float, default=0.05,
                   help="mag a camera's throughput must differ from its telescope's to keep its own")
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
