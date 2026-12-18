"""Model-name rules shared by the NHTSA and EPA steps.

Three agencies, three naming schemes. The general rule (in match_models) is: a name matches
if, after removing spaces and punctuation, it equals ours or starts with it, so "CR-V" picks up
"CR-V AWD" and "F-150" picks up "F-150 SUPER CREW". These tables hold the exceptions that rule
gets wrong. Each one was found by looking at real data; add to them the same way.
"""
import re

# Names that start with ours but are a different vehicle (or a fleet-only version). Keys are
# (make, model), normalized; a candidate is skipped if its normalized name CONTAINS any listed text,
# because NHTSA writes the same thing several ways ("F-150 LIGHTNING", "F-150 (Super Crew) Lightning BEV").
EXCLUDE = {
    ("toyota", "corolla"): ["corollacross"],        # a separate small SUV from 2022
    ("toyota", "prius"): ["priusc", "priusv"],      # different body and size
    ("ram", "1500"): ["1500classic"],               # previous-generation truck sold alongside the new one
    ("chevrolet", "silverado1500"): ["silverado1500ld", "silverado1500ltd", "silverado1500limited"],  # same, 2019
    ("gmc", "sierra1500"): ["sierra1500limited", "sierralimited"],                                    # same, 2019 and 2022
    ("hyundai", "santafe"): ["santafexl"],          # the long three-row version
    ("hyundai", "tucson"): ["fuelcell"],            # hydrogen version, a different powertrain
    ("ford", "f150"): ["lightning"],                # the electric F-150, a different powertrain
    ("ford", "mustang"): ["mache"],                 # an electric SUV that shares the name
    ("ford", "explorer"): ["police"],               # Police Interceptor fleet vehicles
    ("nissan", "rogue"): ["roguesport"],            # a smaller, different SUV
}

# EPA calls some models something else entirely. Used only for FuelEconomy.gov, because
# NHTSA's own split names (SILVERADO 2500) would wrongly match the short form.
EPA_ALIASES = {
    ("chevrolet", "silverado1500"): ["silverado"],   # EPA: "Silverado C15 2WD", "Silverado 4WD"
    ("gmc", "sierra1500"): ["sierra"],               # EPA: "Sierra K15 4WD"
    ("mazda", "mazda3"): ["3"],                      # EPA: "3 4-Door 2WD"; NHTSA: "MAZDA3"
}


def norm(name):
    """'CR-V AWD' -> 'crvawd'. Used only for matching, never shown to users."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _number_runs_on(key, candidate):
    """True if a model name ending in a number continues straight into another digit in the
    candidate: "CX-5" vs "CX-50". A space or dash in between is fine: "3" vs "3 4-Door"."""
    if not key[-1].isdigit():
        return False
    pattern = "[^a-z0-9]*".join(re.escape(ch) for ch in key) + "[0-9]"
    return re.match(pattern, candidate.lower()) is not None


def match_models(model, candidates, make="", aliases=None):
    """Candidate names that are our model name, or start with it (drive, cab and body variants),
    minus known look-alikes. Exact matches come first."""
    keys = [norm(model)] + list(aliases or [])
    skip = EXCLUDE.get((norm(make), norm(model)), [])
    exact, starts = [], []
    for c in candidates:
        n = norm(c)
        if any(s in n for s in skip):
            continue
        if n in keys:
            exact.append(c)
        elif any(n.startswith(k) and not _number_runs_on(k, c) for k in keys):
            starts.append(c)
    return exact + starts


def epa_match(make, model, epa_models):
    return match_models(model, epa_models, make, EPA_ALIASES.get((norm(make), norm(model))))
