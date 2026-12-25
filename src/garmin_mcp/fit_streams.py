"""
Compact FIT stream export and wind/CdA analysis for Garmin Connect MCP Server.

Two tools:
- get_activity_fit_streams: columnar per-second export of selected record
  fields (incl. Connect IQ developer fields), optional downsampling. Roughly
  100x smaller than get_activity_fit_messages with include_records.
- get_activity_wind_analysis: aggregates the Connect IQ weather data field
  (wind_speed_ms, wind_bearing_deg, wind_relative_ms, air_density_kgm3,
  cda_m2) into head/tail/crosswind shares, mean headwind component per lap,
  and a filtered CdA estimate incl. a head-vs-tailwind wind-scale calibration.

No extra dependencies.
"""
import gzip
import io
import json
import math
import statistics
import zipfile
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

try:
    import fitparse
    FITPARSE_AVAILABLE = True
except ImportError:
    FITPARSE_AVAILABLE = False

garmin_client = None

SEMI_TO_DEG = 180.0 / 2 ** 31
G = 9.81

DEFAULT_STREAM_FIELDS = [
    "power", "heart_rate", "cadence", "speed", "altitude", "distance",
    "lat", "lon", "wind_relative_ms", "cda_m2",
]

# Aliases so callers can use short names.
FIELD_ALIASES = {
    "speed": ["enhanced_speed", "speed"],
    "altitude": ["enhanced_altitude", "altitude"],
    "lat": ["position_lat"],
    "lon": ["position_long"],
}


def configure(client):
    global garmin_client
    garmin_client = client


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def _extract_fit_bytes(raw: bytes) -> bytes:
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".fit")]
            if not names:
                raise ValueError("ZIP archive contains no .fit files")
            return zf.read(names[0])
    if raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw)
    return raw


def _download_fit(activity_id: int) -> bytes:
    from garminconnect import Garmin
    downloaded = garmin_client.download_activity(
        activity_id, dl_fmt=Garmin.ActivityDownloadFormat.ORIGINAL
    )
    if not downloaded:
        raise ValueError(f"No FIT data returned for activity {activity_id}")
    return _extract_fit_bytes(bytes(downloaded))


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value
    if isinstance(value, (bytes, bytearray)):
        return None
    if isinstance(value, (list, tuple)):
        return None  # array dev fields (radar etc.) are not streamed
    return value


def _load_fit(fit_bytes: bytes) -> Dict[str, Any]:
    """Parse records, laps and user profile into plain python structures."""
    fitfile = fitparse.FitFile(io.BytesIO(fit_bytes))
    records: List[Dict[str, Any]] = []
    laps: List[Dict[str, Any]] = []
    weight_kg = None
    for msg in fitfile.get_messages():
        name = msg.name
        if name == "record":
            row = {}
            for f in msg.fields:
                if f.name and not f.name.startswith("unknown_"):
                    v = _plain(f.value)
                    if v is not None:
                        row[f.name] = v
            if "timestamp" in row:
                records.append(row)
        elif name == "lap":
            laps.append({
                "start_time": msg.get_value("start_time"),
                "elapsed_s": msg.get_value("total_elapsed_time"),
            })
        elif name == "user_profile" and weight_kg is None:
            w = msg.get_value("weight")
            if isinstance(w, (int, float)) and 30 < w < 200:
                weight_kg = float(w)
    if not records:
        raise ValueError("FIT file contains no record messages")
    t0 = records[0]["timestamp"]
    for r in records:
        r["t"] = (r["timestamp"] - t0).total_seconds()
        if "position_lat" in r:
            r["position_lat"] = r["position_lat"] * SEMI_TO_DEG
        if "position_long" in r:
            r["position_long"] = r["position_long"] * SEMI_TO_DEG
        r["_speed"] = r.get("enhanced_speed", r.get("speed"))
        r["_alt"] = r.get("enhanced_altitude", r.get("altitude"))
    for lap in laps:
        st = lap["start_time"]
        lap["t_start"] = (st - t0).total_seconds() if st else None
        lap["t_end"] = (
            lap["t_start"] + lap["elapsed_s"]
            if lap["t_start"] is not None and lap["elapsed_s"] is not None
            else None
        )
    return {"records": records, "laps": laps, "t0": t0, "weight_kg": weight_kg}


def _resolve_field(name: str, available: set) -> Optional[str]:
    for candidate in FIELD_ALIASES.get(name, [name]):
        if candidate in available:
            return candidate
    return None


def _r(x: Optional[float], nd: int = 2) -> Optional[float]:
    return None if x is None else round(x, nd)


# ---------------------------------------------------------------------------
# Streams
# ---------------------------------------------------------------------------

def build_streams(
    data: Dict[str, Any],
    fields: Optional[List[str]] = None,
    resolution_s: int = 1,
    start_offset_s: float = 0,
    end_offset_s: Optional[float] = None,
) -> Dict[str, Any]:
    records = data["records"]
    available = set()
    for r in records:
        available.update(k for k in r if not k.startswith("_") and k != "t")
    fields = fields or DEFAULT_STREAM_FIELDS
    resolved = {f: _resolve_field(f, available) for f in fields}
    missing = [f for f, src in resolved.items() if src is None]
    cols = {f: src for f, src in resolved.items() if src is not None}

    sel = [
        r for r in records
        if r["t"] >= start_offset_s and (end_offset_s is None or r["t"] <= end_offset_s)
    ]
    res = max(1, int(resolution_s))
    buckets: Dict[int, List[Dict[str, Any]]] = {}
    for r in sel:
        buckets.setdefault(int(r["t"] // res), []).append(r)

    out: Dict[str, List[Any]] = {"t": []}
    for f in cols:
        out[f] = []
    for key in sorted(buckets):
        rows = buckets[key]
        out["t"].append(key * res)
        for f, src in cols.items():
            vals = [row[src] for row in rows if isinstance(row.get(src), (int, float))]
            if not vals:
                out[f].append(None)
            elif src in ("position_lat", "position_long"):
                out[f].append(round(vals[0], 6))
            elif src == "distance":
                out[f].append(round(vals[-1], 1))
            else:
                m = sum(vals) / len(vals)
                out[f].append(round(m, 3) if isinstance(m, float) else m)
    return {
        "start_time_utc": data["t0"].isoformat(),
        "resolution_s": res,
        "n": len(out["t"]),
        "fields": {f: cols[f] for f in cols},
        "missing_fields": missing,
        "available_fields": sorted(available),
        "streams": out,
    }


# ---------------------------------------------------------------------------
# Wind analysis
# ---------------------------------------------------------------------------

def _classify(angle_deg: Optional[float]) -> str:
    if angle_deg is None:
        return "calm"
    if angle_deg < 45:
        return "head"
    if angle_deg > 135:
        return "tail"
    return "cross"


def _circular_mean_deg(values: List[float]) -> Optional[float]:
    if not values:
        return None
    s = sum(math.sin(math.radians(v)) for v in values)
    c = sum(math.cos(math.radians(v)) for v in values)
    return round(math.degrees(math.atan2(s, c)) % 360, 0)


def _aggregate(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    dist = {"head": 0.0, "tail": 0.0, "cross": 0.0, "calm": 0.0}
    w_sum = w_d = p_sum = p_n = v_sum = v_n = air_sum = 0.0
    for r in rows:
        d = r.get("_dd", 0.0)
        dist[r["_class"]] += d
        if r.get("_rel") is not None:
            w_sum += r["_rel"] * d
            w_d += d
        if isinstance(r.get("power"), (int, float)):
            p_sum += r["power"]
            p_n += 1
        if isinstance(r.get("_speed"), (int, float)):
            v_sum += r["_speed"]
            v_n += 1
            if r.get("_rel") is not None:
                air_sum += r["_speed"] + r["_rel"]
    total = sum(dist.values()) or 1.0
    return {
        "distance_m": round(total, 0),
        "share_pct": {k: round(100 * v / total, 1) for k, v in dist.items()},
        "mean_headwind_component_ms": _r(w_sum / w_d if w_d else None, 2),
        "avg_power_w": _r(p_sum / p_n if p_n else None, 0),
        "avg_speed_kmh": _r(3.6 * v_sum / v_n if v_n else None, 1),
        "avg_airspeed_kmh": _r(3.6 * air_sum / v_n if v_n else None, 1),
    }


def _windows(records, window_s, min_speed, min_power):
    """Non-overlapping steady windows with energy terms."""
    out = []
    i = 0
    n = len(records)
    while i < n:
        j = i
        while j + 1 < n and records[j + 1]["t"] - records[i]["t"] < window_s:
            j += 1
        chunk = records[i:j + 1]
        i = j + 1
        if len(chunk) < window_s * 0.9:
            continue
        if any(chunk[k + 1]["t"] - chunk[k]["t"] > 2 for k in range(len(chunk) - 1)):
            continue
        sp = [c.get("_speed") for c in chunk]
        pw = [c.get("power") for c in chunk]
        if any(not isinstance(v, (int, float)) or v < min_speed for v in sp):
            continue
        if any(not isinstance(p, (int, float)) for p in pw):
            continue
        if sum(pw) / len(pw) < min_power or sum(1 for p in pw if p == 0) > 0.1 * len(pw):
            continue
        if any(c.get("_rel") is None or c.get("_rho") is None for c in chunk):
            continue
        a0, a1 = chunk[0].get("_alt"), chunk[-1].get("_alt")
        d0, d1 = chunk[0].get("distance"), chunk[-1].get("distance")
        if None in (a0, a1, d0, d1) or d1 <= d0:
            continue
        dt = chunk[-1]["t"] - chunk[0]["t"] + 1
        out.append({
            "work_j": sum(pw),  # 1 Hz samples
            "dh": a1 - a0,
            "ds": d1 - d0,
            "v0": sp[0],
            "v1": sp[-1],
            "dt": dt,
            "grade_pct": 100 * (a1 - a0) / (d1 - d0),
            "angles": [c["_angle"] for c in chunk if c.get("_angle") is not None],
            "chunk": chunk,
        })
    return out


def _window_cda(w, mass, crr, eta, wind_scale):
    denom = sum(
        0.5 * c["_rho"] * c["_speed"] * max(c["_speed"] + wind_scale * c["_rel"], 0) ** 2
        for c in w["chunk"]
    )
    if denom <= 0:
        return None
    e_aero = (
        eta * w["work_j"]
        - crr * mass * G * w["ds"]
        - mass * G * w["dh"]
        - 0.5 * mass * (w["v1"] ** 2 - w["v0"] ** 2)
    )
    cda = e_aero / denom
    return cda if 0.1 < cda < 0.8 else None


def analyze_wind(
    data: Dict[str, Any],
    system_mass_kg: Optional[float] = None,
    bike_kit_kg: float = 9.5,
    crr: float = 0.004,
    drivetrain_eff: float = 0.976,
    min_speed_ms: float = 5.0,
    min_power_w: float = 80.0,
    window_s: int = 30,
) -> Dict[str, Any]:
    records = data["records"]
    has_wind = any("wind_relative_ms" in r for r in records)
    if not has_wind:
        return {"status": "no_wind_fields",
                "hint": "Connect IQ weather field (wind_relative_ms) not recorded in this FIT."}

    prev_d = None
    ws_list, wb_list, rho_list = [], [], []
    for r in records:
        d = r.get("distance")
        r["_dd"] = max(d - prev_d, 0.0) if (d is not None and prev_d is not None) else 0.0
        if d is not None:
            prev_d = d
        rel, ws = r.get("wind_relative_ms"), r.get("wind_speed_ms")
        r["_rel"] = rel if isinstance(rel, (int, float)) else None
        r["_rho"] = r.get("air_density_kgm3") if isinstance(r.get("air_density_kgm3"), (int, float)) else None
        angle = None
        if r["_rel"] is not None and isinstance(ws, (int, float)) and ws >= 0.3:
            angle = math.degrees(math.acos(max(-1.0, min(1.0, r["_rel"] / ws))))
            ws_list.append(ws)
            if isinstance(r.get("wind_bearing_deg"), (int, float)):
                wb_list.append(r["wind_bearing_deg"])
        if r["_rho"]:
            rho_list.append(r["_rho"])
        r["_angle"] = angle
        r["_class"] = _classify(angle)

    result: Dict[str, Any] = {
        "status": "ok",
        "source": "connect_iq_weather_field (weather data at 10 m, not an on-bike air sensor)",
        "wind": {
            "avg_speed_ms": _r(statistics.mean(ws_list) if ws_list else None, 2),
            "min_speed_ms": _r(min(ws_list) if ws_list else None, 2),
            "max_speed_ms": _r(max(ws_list) if ws_list else None, 2),
            "from_bearing_deg": _circular_mean_deg(wb_list),
            "avg_air_density_kgm3": _r(statistics.mean(rho_list) if rho_list else None, 4),
        },
        "total": _aggregate(records),
        "laps": [],
    }

    for idx, lap in enumerate(data["laps"], start=1):
        if lap.get("t_start") is None or lap.get("t_end") is None:
            continue
        rows = [r for r in records if lap["t_start"] <= r["t"] < lap["t_end"]]
        if rows:
            agg = _aggregate(rows)
            agg["lap"] = idx
            agg["dominant"] = max(("head", "tail", "cross"), key=lambda k: agg["share_pct"][k])
            result["laps"].append(agg)

    # CdA from the device field (filtered seconds)
    field_cda = [
        r["cda_m2"] for r in records
        if isinstance(r.get("cda_m2"), (int, float)) and 0.15 <= r["cda_m2"] <= 0.6
        and isinstance(r.get("_speed"), (int, float)) and r["_speed"] >= min_speed_ms
        and isinstance(r.get("power"), (int, float)) and r["power"] >= min_power_w
    ]

    # Own physics estimate over steady windows
    mass_source = "parameter" if system_mass_kg else None
    if system_mass_kg is None and data.get("weight_kg"):
        system_mass_kg = data["weight_kg"] + bike_kit_kg
        mass_source = "fit_user_profile+{}kg_bike_kit".format(bike_kit_kg)
    cda_block: Dict[str, Any] = {
        "field_median_m2": _r(statistics.median(field_cda) if field_cda else None, 3),
        "field_samples": len(field_cda),
    }
    if system_mass_kg:
        wins = _windows(records, window_s, min_speed_ms, min_power_w)
        for w in wins:
            a = w["angles"]
            w["cls"] = _classify(sum(a) / len(a)) if a else "calm"
        base = [c for c in (_window_cda(w, system_mass_kg, crr, drivetrain_eff, 1.0) for w in wins) if c]
        cda_block.update({
            "model_median_m2": _r(statistics.median(base) if base else None, 3),
            "model_windows": len(base),
            "assumptions": {"system_mass_kg": round(system_mass_kg, 1), "mass_source": mass_source,
                            "crr": crr, "drivetrain_eff": drivetrain_eff, "window_s": window_s},
        })
        head_w = [w for w in wins if w["cls"] == "head"]
        tail_w = [w for w in wins if w["cls"] == "tail"]
        if len(head_w) >= 3 and len(tail_w) >= 3:
            best = None
            for k10 in range(0, 151, 5):
                k = k10 / 100
                h = [c for c in (_window_cda(w, system_mass_kg, crr, drivetrain_eff, k) for w in head_w) if c]
                t = [c for c in (_window_cda(w, system_mass_kg, crr, drivetrain_eff, k) for w in tail_w) if c]
                if len(h) < 3 or len(t) < 3:
                    continue
                mh, mt = statistics.median(h), statistics.median(t)
                diff = abs(mh - mt)
                if best is None or diff < best[0]:
                    best = (diff, k, (mh + mt) / 2, len(h), len(t))
            if best:
                cda_block["head_tail_calibration"] = {
                    "wind_scale": best[1],
                    "cda_m2": round(best[2], 3),
                    "residual_m2": round(best[0], 3),
                    "head_windows": best[3],
                    "tail_windows": best[4],
                    "note": "wind_scale <1 means less wind at rider height than the field reports",
                }
        else:
            cda_block["head_tail_calibration"] = {
                "status": "insufficient_windows",
                "head_windows": len(head_w), "tail_windows": len(tail_w),
            }
    else:
        cda_block["model_status"] = "no_mass (pass system_mass_kg)"
    result["cda"] = cda_block
    return result


# ---------------------------------------------------------------------------
# MCP tools
# ---------------------------------------------------------------------------

def register_tools(app):

    @app.tool()
    async def get_activity_fit_streams(
        activity_id: Union[int, str],
        fields: Optional[List[str]] = None,
        resolution_s: int = 1,
        start_offset_s: float = 0,
        end_offset_s: Optional[float] = None,
    ) -> str:
        """Compact columnar per-second streams from the original FIT file.

        Preferred over get_activity_fit_messages(include_records=True) for any
        time-series work: about 100x smaller, one call for a whole ride.
        Developer fields (Connect IQ, e.g. wind_relative_ms, cda_m2,
        air_density_kgm3) can be requested by name. The response lists
        available_fields so unknown names can be corrected.

        Args:
            activity_id: Garmin activity ID.
            fields: Field names. Short aliases: speed, altitude, lat, lon.
                    Default: power, heart_rate, cadence, speed, altitude,
                    distance, lat, lon, wind_relative_ms, cda_m2.
            resolution_s: Bucket size in seconds (mean per bucket; lat/lon
                          first value, distance last value). Default 1.
            start_offset_s: Start offset in seconds from the first record.
            end_offset_s: End offset in seconds (inclusive), default end.
        """
        if not FITPARSE_AVAILABLE:
            return "fitparse library is not installed."
        try:
            activity_id = int(activity_id)
            data = _load_fit(_download_fit(activity_id))
            result = build_streams(data, fields, resolution_s, start_offset_s, end_offset_s)
            result["activity_id"] = activity_id
            text = json.dumps(result, separators=(",", ":"), ensure_ascii=False)
            if len(text) > 900_000:
                return json.dumps({
                    "error": "result_too_large",
                    "size_chars": len(text),
                    "hint": "Increase resolution_s, reduce fields or narrow the time window.",
                })
            return text
        except Exception as e:
            return f"Error building FIT streams for activity {activity_id}: {e}"

    @app.tool()
    async def get_activity_wind_analysis(
        activity_id: Union[int, str],
        system_mass_kg: Optional[float] = None,
        crr: float = 0.004,
        min_speed_ms: float = 5.0,
        min_power_w: float = 80.0,
        window_s: int = 30,
    ) -> str:
        """Wind and CdA analysis from the Connect IQ weather data field in the FIT.

        Uses wind_speed_ms, wind_bearing_deg and wind_relative_ms (headwind
        component along the direction of travel, positive = headwind) recorded
        per second. Returns distance-weighted head/tail/crosswind shares
        (head <45 deg, tail >135 deg), mean headwind component and airspeed for
        the ride and per lap, plus CdA: the field's own filtered median, a
        physics estimate over steady windows, and a head-vs-tailwind
        calibration that fits a wind scale factor (wind at rider height vs.
        reported weather wind). Wind data comes from weather sources, not an
        on-bike sensor. Returns status no_wind_fields if the field was not
        recorded. Compact result, no raw samples.

        Args:
            activity_id: Garmin activity ID.
            system_mass_kg: Rider + bike + kit. Default: FIT user profile
                            weight + 9.5 kg.
            crr: Rolling resistance coefficient (default 0.004).
            min_speed_ms: Minimum speed for CdA samples/windows (default 5.0).
            min_power_w: Minimum power for CdA samples/windows (default 80).
            window_s: Steady window length for the physics estimate (default 30).
        """
        if not FITPARSE_AVAILABLE:
            return "fitparse library is not installed."
        try:
            activity_id = int(activity_id)
            data = _load_fit(_download_fit(activity_id))
            result = analyze_wind(
                data, system_mass_kg=system_mass_kg, crr=crr,
                min_speed_ms=min_speed_ms, min_power_w=min_power_w, window_s=window_s,
            )
            result["activity_id"] = activity_id
            return json.dumps(result, separators=(",", ":"), ensure_ascii=False)
        except Exception as e:
            return f"Error analysing wind for activity {activity_id}: {e}"

    return app
