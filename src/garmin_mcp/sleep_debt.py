"""
sleep_debt.py  –  Schlafschuld gegen persönliches Schlafziel (garmin-mcp Modul)

Rechnet gegen ein eigenes Schlafziel statt Garmins fixer 8 h (Default 7,0 h
inkl. Nickerchen). Fehlende Nächte zählen nicht als 0 h.
Zielwert per Env-Variable SLEEP_TARGET_H überschreibbar.
"""

import os
import json
import logging
from datetime import date, datetime, timedelta

garmin_client = None

SLEEP_TARGET_H = float(os.getenv("SLEEP_TARGET_H", "7.0"))
DEBT_YELLOW_H = 3.0
DEBT_RED_H = 5.0
HRV_MARGIN_MS = 2.0
SHORT_NIGHT_H = 3.0


def configure(client):
    global garmin_client
    garmin_client = client


def _night(d):
    try:
        raw = garmin_client.get_sleep_data(d) or {}
    except Exception as e:
        logging.warning(f"sleep_debt: get_sleep_data({d}) Fehler: {e}")
        return None
    dto = raw.get("dailySleepDTO") or {}
    sleep_s = dto.get("sleepTimeSeconds")
    if not sleep_s:
        return None
    nap_s = dto.get("napTimeSeconds") or 0
    score = ((dto.get("sleepScores") or {}).get("overall") or {}).get("value")
    total_h = (sleep_s + nap_s) / 3600
    return {
        "date": d,
        "sleep_h": round(sleep_s / 3600, 2),
        "nap_h": round(nap_s / 3600, 2),
        "total_h": round(total_h, 2),
        "delta_h": round(total_h - SLEEP_TARGET_H, 2),
        "score": score,
        "hrv_ms": raw.get("avgOvernightHrv"),
        "flag": "kurz/Schicht?" if total_h < SHORT_NIGHT_H else None,
    }


def _hrv_context(d):
    try:
        s = (garmin_client.get_hrv_data(d) or {}).get("hrvSummary") or {}
        b = s.get("baseline") or {}
        return {
            "weekly_avg_ms": s.get("weeklyAvg"),
            "balanced_low_ms": b.get("balancedLow"),
            "balanced_upper_ms": b.get("balancedUpper"),
            "status": s.get("status"),
        }
    except Exception as e:
        logging.warning(f"sleep_debt: get_hrv_data({d}) Fehler: {e}")
        return {}


def compute(end_date, window_days=7, ref_days=28):
    end = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else date.today()
    span = max(window_days, ref_days)
    nights_all = []
    for back in range(span - 1, -1, -1):
        n = _night((end - timedelta(days=back)).isoformat())
        if n:
            nights_all.append(n)
    win_start = end - timedelta(days=window_days - 1)
    win = [n for n in nights_all if n["date"] >= win_start.isoformat()]
    net = round(sum(n["delta_h"] for n in win), 2)
    gross = round(sum(min(0, n["delta_h"]) for n in win), 2)
    debt = round(max(0.0, -net), 2)
    ref = [n["total_h"] for n in nights_all]
    ref_avg = round(sum(ref) / len(ref), 2) if ref else None
    hit = round(100 * sum(1 for n in win if n["delta_h"] >= 0) / len(win)) if win else None
    hrv = _hrv_context(end.isoformat())
    hrv_low = (hrv.get("weekly_avg_ms") is not None
               and hrv.get("balanced_low_ms") is not None
               and hrv["weekly_avg_ms"] <= hrv["balanced_low_ms"] + HRV_MARGIN_MS)
    if debt >= DEBT_RED_H or (debt >= DEBT_YELLOW_H and hrv_low):
        light, advice = "rot", "Intensität kappen, nur Z1/Z2, Schlaf priorisieren"
    elif debt >= DEBT_YELLOW_H or hrv_low:
        light, advice = "gelb", "Intensität prüfen, harte Einheit nur bei gutem Gefühl"
    else:
        light, advice = "grün", "keine Einschränkung durch Schlaf"
    return {
        "target_h": SLEEP_TARGET_H, "window_days": window_days,
        "nights_in_window": len(win), "missing_nights": window_days - len(win),
        "net_balance_h": net, "gross_deficit_h": gross, "sleep_debt_h": debt,
        "target_hit_rate_pct": hit, f"avg_total_h_{ref_days}d": ref_avg,
        "hrv": hrv, "hrv_near_low": hrv_low,
        "traffic_light": light, "advice": advice, "nights": win,
    }


def register_tools(app):
    @app.tool()
    async def get_sleep_debt(end_date: str = "", window_days: int = 7) -> str:
        """Schlafschuld gegen das persönliche Schlafziel (SLEEP_TARGET_H) (Default 7 h inkl.
        Nickerchen, statt Garmins fixer 8 h). Netto-Bilanz, Schuld, Zielerreichung,
        28-Nächte-Schnitt, HRV vs. Baseline und Ampel grün/gelb/rot.

        Args:
            end_date: Letzte Nacht (Aufwachtag) als YYYY-MM-DD, leer = heute
            window_days: Fenster in Nächten (Default 7, max 28)
        """
        window_days = max(1, min(int(window_days), 28))
        try:
            return json.dumps(compute(end_date, window_days), ensure_ascii=False, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    return app
