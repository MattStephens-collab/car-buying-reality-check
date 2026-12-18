"""NHTSA vPIC: decode a VIN and list official model names. https://vpic.nhtsa.dot.gov/api/"""
from .config import VPIC
from .http import get_json


def decode_vin(vin):
    payload = get_json(f"{VPIC}/DecodeVinValues/{vin.strip().upper()}", params={"format": "json"})
    return parse_vin(payload)


def parse_vin(payload):
    r = (payload.get("Results") or [{}])[0]
    errors = r.get("ErrorCode", "0")
    return {
        "year": int(r["ModelYear"]) if str(r.get("ModelYear", "")).isdigit() else None,
        "make": r.get("Make", "").title(),
        "model": r.get("Model", ""),
        "trim": r.get("Trim", ""),
        "body": r.get("BodyClass", ""),
        "drive": r.get("DriveType", ""),
        "ok": str(errors).split(",")[0].strip() == "0",
        "error_text": r.get("ErrorText", ""),
    }


def models_for(make, year):
    payload = get_json(f"{VPIC}/GetModelsForMakeYear/make/{make}/modelyear/{year}", params={"format": "json"})
    return sorted({m["Model_Name"] for m in payload.get("Results") or []})
