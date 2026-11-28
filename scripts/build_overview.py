"""Build the one-page overview (docs/overview.pdf, docs/overview.png) from outputs/.

Every number on the page is read from the files `mvlab var` and `mvlab pd` write; the conclusions
are read from the validation reports. Run those first.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from _page import BAD, BLUE, GOOD, INK2, M, ORANGE, W, WARN, Page

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
REPO_URL = "github.com/narasimhamungi/var-pd-model-validation"
NAMES = {"full_revaluation_hs": "Full revaluation HS", "delta_gamma_hs": "Delta-gamma HS",
         "delta_hs": "Delta HS", "delta_normal": "Delta-normal"}
SEV = {"High": BAD, "Medium": WARN, "Low": BLUE}


def conclusions(md: Path) -> dict[str, str]:
    return {m: c.strip(" .") for m, c in re.findall(r"- \*\*([\w ()]+?):\*\* (.+)", md.read_text())}


def main() -> None:
    var = pd.read_csv(OUT / "var_results.csv").set_index("method")
    vf = pd.read_csv(OUT / "var_findings.csv")
    pf = pd.read_csv(OUT / "pd_findings.csv")
    grades = pd.read_csv(OUT / "pd_grades.csv")
    pd_sum = json.loads((OUT / "pd_summary.json").read_text())
    vc, pc = conclusions(OUT / "var_validation.md"), conclusions(OUT / "pd_validation.md")
    findings = pd.concat([vf, pf])
    sev = findings["severity"].value_counts()
    champ, chall = pd_sum["gbm"], pd_sum["scorecard"]

    after = {}
    for _, r in vf[vf["test"].str.startswith("Christoffersen")].iterrows():
        m = re.search(r"after an exception day ([\d.]+)% against ([\d.]+)%", r["evidence"])
        meth = re.search(r"\((\w+)\)", r["test"]).group(1)
        if m:
            after[meth] = (float(m.group(1)), float(m.group(2)))

    p = Page("Model validation of a VaR model and a PD model",
             "Model validation applied to two models from this portfolio: the options-book VaR and expected-shortfall "
             "engine and the consumer-loan probability-of-default model. Each gets an inventory entry, tests on a "
             "frozen and hashed copy of its outputs, findings graded by a published rubric, and a conclusion.",
             title_size=14)
    y = p.flow(["Model inventory\nowner, use,\nlimits", "Frozen copy of\nmodel outputs\n(SHA-256)",
                "VaR: coverage,\nindependence,\nES tests", "PD: ranking,\ncalibration\nby grade",
                "Findings graded\nby a written\nrubric", "Conclusion and\ngrounded\ncommentary"], p.y0)
    fit = sum(v.lower().startswith("fit") for v in vc.values())
    y = p.tiles([(f"{sev.get('High', 0)} / {sev.get('Medium', 0)} / {sev.get('Low', 0)}", "findings rated High /\nMedium / Low"),
                 (f"{fit} of {len(vc)}", "VaR methods fit for use" + (",\nall with conditions" if all(
                     "condition" in v for v in vc.values() if v.lower().startswith("fit")) else "")),
                 (f"{champ['auc_test']:.3f}", f"champion PD AUC on {champ['loans']:,}\nout-of-time loans"),
                 (f"{after['full_revaluation_hs'][0]:.1f}%", "break rate the day after a\nbreak (vs "
                  f"{after['full_revaluation_hs'][1]:.1f}% otherwise)")], y + 5)

    # chart 1: clustering of VaR breaks
    order = [m for m in NAMES if m in after]
    a1 = p.chart(M + 30, y + 13, 60, 40, "VaR breaks cluster: break rate (%)", grid="x")
    for i, m in enumerate(order[::-1]):
        a1.barh(i + 0.18, after[m][0], height=0.34, color=ORANGE)
        a1.barh(i - 0.18, after[m][1], height=0.34, color=BLUE)
        a1.text(after[m][0] + 0.4, i + 0.18, f"{after[m][0]:.1f}", va="center", fontsize=6.1)
        a1.text(after[m][1] + 0.4, i - 0.18, f"{after[m][1]:.1f}", va="center", fontsize=6.1)
    a1.set_yticks(range(len(order)), [NAMES[m] for m in order[::-1]], fontsize=6.3)
    a1.tick_params(axis="y", length=0)
    a1.spines["left"].set_visible(False)
    a1.set_xlim(0, max(v[0] for v in after.values()) * 1.25)
    a1.set_ylim(-0.6, len(order) + 0.4)
    a1.legend(handles=[plt_patch(ORANGE), plt_patch(BLUE)], labels=["day after a break", "other days"],
              fontsize=6.1, frameon=False, loc="upper right", ncol=2, bbox_to_anchor=(1.0, 1.06))

    # chart 2: PD calibration by grade, champion
    g = grades[grades["model"] == "gbm"]
    a2 = p.chart(118, y + 13, W - M - 118, 40, "Champion PD by grade: predicted vs observed (%)")
    x = range(len(g))
    a2.bar([i - 0.2 for i in x], g["pd_mean"] * 100, width=0.38, color=BLUE, label="predicted PD")
    a2.bar([i + 0.2 for i in x], g["default_rate"] * 100, width=0.38, color=ORANGE, label="observed default rate")
    a2.set_xticks(list(x), g["grade"])
    a2.legend(fontsize=6.1, frameon=False, loc="upper left")

    # findings table
    y2 = y + 13 + 40 + 12
    p.heading("Findings", M, y2, size=9)
    rows = []
    for _, r in findings.sort_values("severity", key=lambda c: c.map({"High": 0, "Medium": 1, "Low": 2})).iterrows():
        test, text = r["test"], re.split(r";|\. ", re.sub(r"\s+", " ", r["statement"]))[0].rstrip(".")
        for k, v in NAMES.items():
            test, text = test.replace(k, v), text.replace(k + ": ", "")
        rows.append([r["severity"], test, text[0].upper() + text[1:]])
    ty = p.table(M, y2 + 5, [("Severity", 0, "l"), ("Test", 16, "l"), ("Finding", 84, "l")], rows, row_h=4.6, size=6.2)
    y3 = ty + 4

    pass_fail = [m for m in NAMES if m in var.index and var.loc[m, "kupiec_p"] >= 0.05
                 and var.loc[m, "independence_p"] < 0.05]
    rel = g.assign(gap=lambda d: d["pd_mean"] / d["default_rate"] - 1)
    worst = rel.sort_values("gap").iloc[0]
    p.heading("What the validation concludes", M, y3, size=9.5)
    end = p.bullets([
        "VaR: " + "; ".join(f"{NAMES.get(m, m)} {c[0].lower() + c[1:]}" for m, c in vc.items()) + ".",
        f"{' and '.join(NAMES[m] for m in pass_fail)} pass the coverage test but fail independence: breaks bunch "
        f"together, so a count over the whole sample flatters them.",
        f"PD: " + "; ".join(f"{m} {c[0].lower() + c[1:]}" for m, c in pc.items()) + f". The champion's AUC is "
        f"{champ['auc_test']:.3f} ({champ['auc_test_low']:.3f} to {champ['auc_test_high']:.3f}) against "
        f"{chall['auc_test']:.3f}; mean PD {champ['mean_pd']:.2%} against {champ['default_rate']:.2%} observed. The "
        f"largest under-prediction by grade is {worst['grade']} at {-worst['gap']:.0%}.",
    ], y3 + 6.5, width=130, size=7.3)
    p.footer("Self-validation: PRA SS1/23 expects validation to be independent of development, and here the same "
             "person did both. The rubric and thresholds are in docs/rubric.md. Built by scripts/build_overview.py from "
             f"outputs/. {REPO_URL}", end)
    p.save(ROOT / "docs")


def plt_patch(color):
    import matplotlib.pyplot as plt
    return plt.Rectangle((0, 0), 1, 1, color=color)


if __name__ == "__main__":
    main()
