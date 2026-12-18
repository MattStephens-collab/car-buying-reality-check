"""Print a quick report in the terminal.

    python -m carcheck.report 2017 Honda CR-V
    python -m carcheck.report --vin 5J6RW2H85HL000000
"""
import argparse

from . import build, vpic


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("year", nargs="?")
    p.add_argument("make", nargs="?")
    p.add_argument("model", nargs="?")
    p.add_argument("--vin")
    p.add_argument("--skip-fuel", action="store_true")
    a = p.parse_args(argv)
    if a.vin:
        car = vpic.decode_vin(a.vin)
        if not car["ok"] or not car["year"]:
            raise SystemExit(f"Could not decode VIN: {car['error_text']}")
        year, make, model = car["year"], car["make"], car["model"]
        print(f"VIN decodes to {year} {make} {model} {car['trim']} ({car['body']}, {car['drive']})")
    else:
        if not (a.year and a.make and a.model):
            p.error("give YEAR MAKE MODEL or --vin")
        year, make, model = int(a.year), a.make, a.model

    r, _ = build.build_car(year, make, model, a.skip_fuel)
    c = r["complaints"]
    print(f"\n{year} {make} {model}")
    print(f"  Recalls: {len(r['recalls'])}")
    for x in r["recalls"][:10]:
        flag = "  ** PARK IT **" if x["park_it"] else ""
        print(f"    {x['date']}  {x['campaign']}  {x['component']}{flag}")
    print(f"  Complaints: {c['total']} (crashes {c['crashes']}, fires {c['fires']}, injuries {c['injuries']}, deaths {c['deaths']})")
    for comp, n in c["top_components"][:5]:
        print(f"    {n:>5}  {comp}")
    for rt in r["ratings"]:
        print(f"  Crash rating: {rt['variant']}: overall {rt['overall'] or 'not rated'}")
    for f in r["fuel"]:
        if f["mpg_combined"]:
            unit = "MPGe" if f.get("electric") else "mpg"
            print(f"  Fuel: {f['epa_model']} {f['option']}: {f['mpg_combined']:.0f} {unit} combined")
    if r["fuel_error"]:
        print(f"  Fuel data unavailable: {r['fuel_error']}")


if __name__ == "__main__":
    main()
