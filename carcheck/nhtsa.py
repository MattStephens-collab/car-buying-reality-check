"""NHTSA recalls, complaints and 5-star safety ratings by year, make and model.
Endpoints from https://www.nhtsa.gov/nhtsa-datasets-and-apis (parameters are case-sensitive)."""
from collections import Counter
from datetime import datetime
from urllib.parse import quote

import json

from .config import NHTSA
from .http import ClientError, get_json
from .names import match_models, norm


def get_or_empty(url, params=None):
    """NHTSA answers "no results" with HTTP 400 plus a normal JSON body ("Count": 0).
    Treat that as an empty list; any other 400 is a real error."""
    try:
        return get_json(url, params=params)
    except ClientError as err:
        try:
            body = json.loads(err.body)
        except ValueError:
            raise err
        if body.get("Count", body.get("count")) == 0:
            return body
        raise


def _params(year, make, model):
    return {"make": make, "model": model, "modelYear": str(year)}


def fetch_recalls(year, make, model):
    return parse_recalls(get_or_empty(f"{NHTSA}/recalls/recallsByVehicle", params=_params(year, make, model)))


def fetch_complaints(year, make, model):
    return parse_complaints(get_or_empty(f"{NHTSA}/complaints/complaintsByVehicle", params=_params(year, make, model)))


def rated_models(year, make):
    """Model names NHTSA's crash-test program uses for a make and year."""
    payload = get_or_empty(f"{NHTSA}/SafetyRatings/modelyear/{year}/make/{quote(make)}")
    return [r["Model"] for r in payload.get("Results") or []]


def filed_models(year, make, issue_type):
    """Model names that have complaints ("c") or recalls ("r") filed under them. The endpoint
    returns only 15 or so names unless asked for more, so ask for a big page."""
    payload = get_or_empty(f"{NHTSA}/products/vehicle/models",
                           params={"modelYear": str(year), "make": make, "issueType": issue_type, "max": "1000"})
    return [r["model"] for r in payload.get("results") or []]


def name_variants(year, make, model):
    """Every name NHTSA files this car under. NHTSA often splits one model by cab or body
    ("1500 CREW CAB", "F-150 SUPER CREW"), and complaints are filed under those names. We take
    the name as given plus every complaint, recall and crash-test name that starts with it,
    minus known look-alikes such as COROLLA CROSS (see names.py)."""
    rated = match_models(model, rated_models(year, make), make)
    filed = filed_models(year, make, "c") + filed_models(year, make, "r")
    names, seen = [model], {norm(model)}
    for n in match_models(model, rated + filed, make):
        if norm(n) not in seen:
            seen.add(norm(n)); names.append(n)
    return names, rated


def fetch_all(year, make, model):
    """Recalls, complaints and ratings for a car across all its NHTSA names, duplicates removed."""
    names, rated = name_variants(year, make, model)
    recalls, complaints = {}, {}
    for name in names:
        for r in fetch_recalls(year, make, name):
            recalls.setdefault(r["campaign"], r)
        for c in fetch_complaints(year, make, name):
            complaints.setdefault(c["odi"], c)
    recalls = sorted(recalls.values(), key=lambda x: x["date"], reverse=True)
    return recalls, list(complaints.values()), fetch_ratings(year, make, rated), names


def fetch_ratings(year, make, rated_names):
    """Crash-test ratings are per variant (e.g. AWD vs FWD): list each name's variants, then
    fetch each one's detail."""
    variants = []
    for name in rated_names:
        base = f"{NHTSA}/SafetyRatings/modelyear/{year}/make/{quote(make)}/model/{quote(name)}"
        variants += get_or_empty(base).get("Results") or []
    out, seen = [], set()
    for v in variants:
        if v["VehicleId"] in seen:
            continue
        seen.add(v["VehicleId"])
        detail = get_or_empty(f"{NHTSA}/SafetyRatings/VehicleId/{v['VehicleId']}").get("Results") or []
        if detail:
            out.append(parse_rating(detail[0]))
    return out


def parse_recalls(payload):
    """Note: NHTSA writes recall dates as day/month/year but complaint dates as month/day/year."""
    rows = []
    for r in payload.get("results") or []:
        received = r.get("ReportReceivedDate", "")
        try:  # recalls use day/month/year
            received = datetime.strptime(received, "%d/%m/%Y").date().isoformat()
        except ValueError:
            pass
        rows.append({
            "campaign": r.get("NHTSACampaignNumber", ""),
            "date": received,
            "component": r.get("Component", ""),
            "summary": " ".join((r.get("Summary") or "").split()),
            "consequence": " ".join((r.get("Consequence") or "").split()),
            "remedy": " ".join((r.get("Remedy") or "").split()),
            "park_it": bool(r.get("parkIt")),
            "park_outside": bool(r.get("parkOutSide")),
        })
    rows.sort(key=lambda x: x["date"], reverse=True)
    return rows


def parse_complaints(payload):
    rows = []
    for c in payload.get("results") or []:
        filed = c.get("dateComplaintFiled", "")
        try:  # complaints use month/day/year
            filed = datetime.strptime(filed, "%m/%d/%Y").date().isoformat()
        except ValueError:
            pass
        rows.append({
            "odi": c.get("odiNumber"),
            "filed": filed,
            "components": [x.strip() for x in (c.get("components") or "").split(",") if x.strip()],
            "crash": bool(c.get("crash")),
            "fire": bool(c.get("fire")),
            "injuries": int(c.get("numberOfInjuries") or 0),
            "deaths": int(c.get("numberOfDeaths") or 0),
            "summary": " ".join((c.get("summary") or "").split()),
        })
    return rows


def first_three_years(rows, model_year, today_year):
    """Complaints filed by the end of the second calendar year after the model year, which
    is roughly a car's first three years on the road (sales start the autumn before).
    Older cars have simply had more time to collect complaints, so this window makes model
    years comparable. None when that window hasn't finished yet."""
    last = model_year + 2
    if last >= today_year:
        return None
    return sum(1 for r in rows if r["filed"][:4].isdigit() and int(r["filed"][:4]) <= last)


def summarize_complaints(rows, top=8, model_year=None, today_year=None):
    comp = Counter(x for r in rows for x in r["components"])
    by_year = Counter(r["filed"][:4] for r in rows if r["filed"][:4].isdigit())
    return {
        "total": len(rows),
        "first_3_years": first_three_years(rows, model_year, today_year) if model_year else None,
        "crashes": sum(r["crash"] for r in rows),
        "fires": sum(r["fire"] for r in rows),
        "injuries": sum(r["injuries"] for r in rows),
        "deaths": sum(r["deaths"] for r in rows),
        "top_components": comp.most_common(top),
        "by_year_filed": sorted(by_year.items()),
    }


def _stars(v):
    return int(v) if str(v).isdigit() else None


def parse_rating(r):
    return {
        "variant": r.get("VehicleDescription", ""),
        "vehicle_id": r.get("VehicleId"),
        "overall": _stars(r.get("OverallRating")),
        "front": _stars(r.get("OverallFrontCrashRating")),
        "side": _stars(r.get("OverallSideCrashRating")),
        "rollover": _stars(r.get("RolloverRating")),
        "rollover_risk": r.get("RolloverPossibility"),
        "investigations": r.get("InvestigationCount"),
    }
