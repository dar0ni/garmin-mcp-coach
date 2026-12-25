"""
Workout execution from the original FIT file.

Garmin writes the planned workout into the activity FIT when a scheduled
workout is run on the device (workout + workout_step messages, lap
wkt_step_index). It also stores the "Ausfuehrungswert" (workout execution
score) and the post-activity Feel/RPE prompt in undocumented session fields:

    session field 185 -> execution score in % (App: "Ausfuehrungswert")
    session field 192 -> feel 0-100 (0 sehr schwach ... 75 stark, 100 sehr stark)
    session field 193 -> RPE x10 (20 = 2/10)

Mapping verified empirically against the Garmin Connect app. Garmin does not document these
fields; treat them as best effort. Feel/RPE edited later in Garmin Connect
are not written back into the FIT, get_activity has the current values.

Activities recorded outside a Garmin device (e.g. indoor trainer
apps) carry no workout messages and no score.
"""
import datetime
import io
import json
from typing import Any, Dict, List, Optional

from garmin_mcp.activity_analysis import _extract_fit_bytes

try:
    import fitparse
    FITPARSE_AVAILABLE = True
except ImportError:
    FITPARSE_AVAILABLE = False

garmin_client = None

FIELD_EXECUTION_SCORE = 185
FIELD_FEEL = 192
FIELD_RPE = 193

MAX_RANGE_DAYS = 14
DEFAULT_SKIP_TYPES = ("walking", "hiking")


def configure(client):
    """Configure the module with the Garmin client instance"""
    global garmin_client
    garmin_client = client


def _field_by_number(message, number: int):
    """Raw value of a FIT field by definition number (works for unknown fields)."""
    for field in message.fields:
        if getattr(field, "def_num", None) == number:
            return field.value
    return None


def _value(message, name: str):
    try:
        value = message.get_value(name)
    except Exception:
        return None
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return value


def _clean(d: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}


def _step(message) -> Dict[str, Any]:
    step = {
        "index": _value(message, "message_index"),
        "name": _value(message, "wkt_step_name"),
        "intensity": _value(message, "intensity"),
        "duration_type": _value(message, "duration_type"),
        "duration_s": _value(message, "duration_time"),
        "duration_distance_m": _value(message, "duration_distance"),
        "duration_reps": _value(message, "duration_reps"),
        "repeat_from_step": _value(message, "duration_step"),
        "repeat_count": _value(message, "repeat_steps"),
        "target_type": _value(message, "target_type"),
        "notes": _value(message, "notes"),
        "exercise_category": _value(message, "exercise_category"),
    }
    # Custom target bounds, raw as stored in the FIT. Encoding per FIT profile:
    # heart rate >100 may mean bpm+100, power >1000 means W+1000, speed in m/s.
    # Garmin Connect workouts with bpm ranges have been seen stored as plain bpm.
    for low, high, key in (
        ("custom_target_heart_rate_low", "custom_target_heart_rate_high", "hr"),
        ("custom_target_power_low", "custom_target_power_high", "power"),
        ("custom_target_speed_low", "custom_target_speed_high", "speed"),
        ("custom_target_cadence_low", "custom_target_cadence_high", "cadence"),
        ("custom_target_value_low", "custom_target_value_high", "value"),
    ):
        if key == "value" and any(k.startswith("target_") and k.endswith("_low_raw") for k in step):
            continue
        lo, hi = _value(message, low), _value(message, high)
        if lo is not None or hi is not None:
            step[f"target_{key}_low_raw"] = lo
            step[f"target_{key}_high_raw"] = hi
    zone = _value(message, "target_hr_zone") or _value(message, "target_power_zone")
    if zone:
        step["target_zone"] = zone
    return _clean(step)


def _lap(message, number: int) -> Dict[str, Any]:
    return _clean({
        "lap_number": number,
        "workout_step_index": _value(message, "wkt_step_index"),
        "intensity": _value(message, "intensity"),
        "start_time": _value(message, "start_time"),
        "timer_time_s": _value(message, "total_timer_time"),
        "distance_m": _value(message, "total_distance"),
        "avg_heart_rate_bpm": _value(message, "avg_heart_rate"),
        "max_heart_rate_bpm": _value(message, "max_heart_rate"),
        "avg_power_w": _value(message, "avg_power"),
        "normalized_power_w": _value(message, "normalized_power"),
        "avg_speed_mps": _value(message, "enhanced_avg_speed") or _value(message, "avg_speed"),
        "repetitions": _value(message, "repetition_num"),
    })


def parse_workout_execution(fit_bytes: bytes) -> Dict[str, Any]:
    """Extract planned workout, execution score, feel/RPE and laps per step."""
    fitfile = fitparse.FitFile(io.BytesIO(_extract_fit_bytes(fit_bytes)))

    session: Optional[Dict[str, Any]] = None
    workout: Optional[Dict[str, Any]] = None
    steps: List[Dict[str, Any]] = []
    laps: List[Dict[str, Any]] = []

    for message in fitfile.get_messages():
        name = message.name
        if name == "session" and session is None:
            score = _field_by_number(message, FIELD_EXECUTION_SCORE)
            feel = _field_by_number(message, FIELD_FEEL)
            rpe_raw = _field_by_number(message, FIELD_RPE)
            session = _clean({
                "sport": _value(message, "sport"),
                "sub_sport": _value(message, "sub_sport"),
                "start_time": _value(message, "start_time"),
                "timer_time_s": _value(message, "total_timer_time"),
                "execution_score_pct": score,
                "feel": feel,
                "rpe": round(rpe_raw / 10, 1) if isinstance(rpe_raw, (int, float)) else None,
            })
        elif name == "workout":
            workout = _clean({
                "name": _value(message, "wkt_name"),
                "description": _field_by_number(message, 17),
                "sport": _value(message, "sport"),
                "num_valid_steps": _value(message, "num_valid_steps"),
            })
        elif name == "workout_step":
            steps.append(_step(message))
        elif name == "lap":
            laps.append(_lap(message, len(laps) + 1))

    session = session or {}
    result: Dict[str, Any] = {
        "has_workout": workout is not None,
        **session,
    }
    if workout is not None:
        workout["steps"] = steps
        result["workout"] = workout
        # Time per planned step, from laps tagged with wkt_step_index
        per_step: Dict[int, float] = {}
        for lap in laps:
            idx = lap.get("workout_step_index")
            if idx is not None:
                per_step[idx] = per_step.get(idx, 0.0) + float(lap.get("timer_time_s") or 0)
        for step in steps:
            idx = step.get("index")
            if idx in per_step:
                step["actual_time_s"] = round(per_step[idx], 1)
    result["laps"] = laps
    result["field_note"] = (
        "execution_score_pct/feel/rpe from undocumented session fields "
        "185/192/193 (empirisch verifiziert 27.11.2026); feel 0-100: "
        "0 sehr schwach, 25 schwach, 50 normal, 75 stark, 100 sehr stark"
    )
    return result


def _download_and_parse(activity_id: int) -> Dict[str, Any]:
    from garminconnect import Garmin

    raw = garmin_client.download_activity(
        activity_id, dl_fmt=Garmin.ActivityDownloadFormat.ORIGINAL
    )
    if not raw:
        return {"activity_id": activity_id, "error": "no FIT data returned"}
    parsed = parse_workout_execution(bytes(raw))
    return {"activity_id": activity_id, **parsed}


def _date(s: str) -> datetime.date:
    return datetime.date.fromisoformat(s)


def register_tools(app):
    """Register workout execution tools with the MCP server app"""

    @app.tool()
    async def get_activity_workout_execution(
        activity_id: Optional[int] = None,
        start_date: str = "",
        end_date: str = "",
        include_all: bool = False,
    ) -> str:
        """Planned workout, execution score (Ausfuehrungswert), feel and RPE of activities.

        Reads the original FIT: the workout the device ran (name, steps,
        targets), Garmin's execution score in %, the post-activity feel
        (0-100, 75 = stark) and RPE (0-10), plus laps mapped to workout steps.
        Use it to check plan vs. actual: a scheduled workout done on a Garmin
        device disappears from get_scheduled_workouts, this shows which
        activity executed it and how well.

        Either pass activity_id, or start_date/end_date (YYYY-MM-DD, max 14
        days) to scan all activities in the range. In range mode walking and
        hiking are skipped and only activities that ran a workout are
        returned in "executed"; set include_all=True to list the others too.

        Args:
            activity_id: Garmin activity ID (single activity mode)
            start_date: Range start YYYY-MM-DD (range mode)
            end_date: Range end YYYY-MM-DD (range mode, default = start_date)
            include_all: Range mode: also list activities without a workout
        """
        if not FITPARSE_AVAILABLE:
            return "fitparse library is not installed. Install it with: pip install fitparse"

        try:
            if activity_id is not None:
                return json.dumps(_download_and_parse(int(activity_id)), indent=2, default=str)

            if not start_date:
                return "Pass activity_id or start_date (YYYY-MM-DD)."
            end_date = end_date or start_date
            start, end = _date(start_date), _date(end_date)
            if end < start:
                return "end_date must not be before start_date."
            if (end - start).days + 1 > MAX_RANGE_DAYS:
                return f"Range too long: maximum {MAX_RANGE_DAYS} days."

            activities = garmin_client.connectapi(
                garmin_client.garmin_connect_activities,
                params={"startDate": start_date, "endDate": end_date, "start": "0", "limit": "100"},
            ) or []

            executed, without, skipped, errors = [], [], [], []
            for act in activities:
                aid = act.get("activityId")
                type_key = (act.get("activityType") or {}).get("typeKey", "")
                summary = {
                    "activity_id": aid,
                    "name": act.get("activityName"),
                    "type": type_key,
                    "start_time_local": act.get("startTimeLocal"),
                }
                if type_key in DEFAULT_SKIP_TYPES:
                    skipped.append(summary)
                    continue
                try:
                    parsed = _download_and_parse(int(aid))
                except Exception as e:  # keep scanning the rest
                    errors.append({**summary, "error": str(e)})
                    continue
                if parsed.get("has_workout"):
                    executed.append({**summary, **{
                        k: parsed.get(k) for k in (
                            "execution_score_pct", "feel", "rpe", "workout", "laps"
                        ) if parsed.get(k) is not None
                    }})
                else:
                    without.append({**summary, **{
                        k: parsed[k] for k in ("feel", "rpe") if k in parsed
                    }})

            result: Dict[str, Any] = {
                "date_range": {"start": start_date, "end": end_date},
                "activities_scanned": len(activities) - len(skipped),
                "executed": executed,
                "without_workout_count": len(without),
                "skipped_types": list(DEFAULT_SKIP_TYPES),
                "skipped_count": len(skipped),
            }
            if include_all:
                result["without_workout"] = without
            if errors:
                result["errors"] = errors
            return json.dumps(result, indent=2, default=str)

        except Exception as e:
            return f"Error reading workout execution: {str(e)}"

    return app
