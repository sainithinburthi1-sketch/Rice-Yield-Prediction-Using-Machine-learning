"""Telangana-only evaluation. Fit on prior yields for the same district and season."""

import csv, json
from collections import defaultdict
import numpy as np
from sklearn.metrics import r2_score
from models.harvest import train, lags, ROOT
from models.prepare_regional_data import FILE


def regional(compare=False):
    d = defaultdict(dict)
    districts = set()
    with open(ROOT / "data" / FILE) as f:
        for r in csv.DictReader(f):
            if r["state"] != "Telangana":
                raise ValueError("Unexpected state")
            districts.add(r["district"])
            key = r["district"] + " / " + r["season"]
            year = int(r["start_year"])
            if year in d[key]:
                raise ValueError("Duplicate year")
            d[key][year] = float(r["yield_kg_ha"])
    rows = lags(d)
    m = train(rows, 2019, 2018, compare)
    m["state"] = "Telangana"
    m["metrics"]["series"] = m["metrics"].pop("sites")
    m["metrics"]["districts"] = len({k.split(" / ")[0] for _, k, *_ in rows})
    x = np.array([r[2:] for r in rows if r[0] == 2019])
    y = x[:, -1]
    pred = m["base"] + (x[:, :3] - m["means"]) @ m["weights"]

    def score(p):
        return dict(
            mae_kg_ha=round(float(np.mean(abs(y - p))), 2),
            rmse_kg_ha=round(float(np.mean((y - p) ** 2) ** 0.5), 2),
            r2=round(float(r2_score(y, p)), 4),
        )

    report = dict(
        state="Telangana",
        records=sum(map(len, d.values())),
        districts=len(districts),
        seasons=["Kharif", "Rabi"],
        years="2013-14 to 2019-20",
        test_year="2019-20",
        test_metrics=score(pred),
        last_year=score(x[:, -2]),
        **{"validation": m["metrics"]},
    )
    print(report, m["low"], m["high"])
    examples = {}
    for key, series in sorted(d.items()):
        if not all(y in series for y in (2017, 2018, 2019)):
            continue
        values = [series[y] for y in (2017, 2018, 2019)]
        if all(lo <= v <= hi for lo, v, hi in zip(m["low"], values, m["high"])):
            examples["Telangana / " + key] = [2019, *values]
    print(len(examples), examples.get("Telangana / Karimnagar / Kharif"))
    (ROOT.parent / "docs/examples.json").write_text(
        json.dumps(examples, indent=2) + "\n"
    )
    for folder in (ROOT / "data", ROOT.parent / "docs"):
        (folder / "regional_metrics.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
        path = folder / "harvest.json"
        out = json.loads(path.read_text())
        out["district"] = m
        path.write_text(json.dumps(out, indent=2) + "\n")
    return m


if __name__ == "__main__":
    import sys

    regional("--compare" in sys.argv)
