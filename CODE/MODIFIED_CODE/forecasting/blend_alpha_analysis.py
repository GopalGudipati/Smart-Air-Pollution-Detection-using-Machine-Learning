"""Level-3.11: worst-case analysis of blend alpha from blend_evaluation.json.

For each horizon and alpha in {0.0..1.0}, computes across the three evaluated
segments (Level-2 test 2022-23, snapshot week, OpenAQ segment):
  ratio(segment, alpha) = RMSE(alpha, segment) / min(RMSE(persistence), RMSE(model))
  worst_case(alpha)     = max over segments of ratio
and reports the worst-case-optimal alpha per horizon next to the deployed 0.5.
Pure JSON arithmetic on blend_evaluation.py output -- no model fitting.

    python -m forecasting.blend_alpha_analysis
Writes models_forecast/blend_alpha_analysis.json.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SRC = BASE / "models_forecast" / "blend_evaluation.json"
OUT = BASE / "models_forecast" / "blend_alpha_analysis.json"
SEGMENTS = ["level2_test_2022_2023", "snapshot_week", "openaq_segment"]


def main():
    ev = json.loads(SRC.read_text())
    results = {}
    for horizon, block in ev["by_horizon"].items():
        rows = []
        for i in range(11):
            alpha = round(i * 0.1, 1)
            ratios = {}
            for seg in SEGMENTS:
                r = block["segments"][seg]["by_alpha_rmse"]
                if not r:
                    continue
                best_component = min(r["0.0"], r["1.0"])
                ratios[seg] = round(r[str(alpha)] / best_component, 3) if best_component else None
            worst = max(v for v in ratios.values() if v is not None) if ratios else None
            rows.append({"alpha": alpha, "ratios_vs_best_component": ratios, "worst_case": worst})
        best_row = min(rows, key=lambda r: r["worst_case"])
        at_half = next(r for r in rows if r["alpha"] == 0.5)
        results[horizon] = {"rows": rows, "worst_case_optimal_alpha": best_row["alpha"],
                            "worst_case_at_0.5": at_half["worst_case"],
                            "worst_case_at_optimal": best_row["worst_case"]}
        print(f"+{horizon}h: worst-case optimal alpha={best_row['alpha']} (worst {best_row['worst_case']:.3f}) "
              f"| alpha=0.5 worst {at_half['worst_case']:.3f} | alpha=0.9 worst "
              f"{next(r['worst_case'] for r in rows if r['alpha'] == 0.9):.3f}")
    OUT.write_text(json.dumps({"by_horizon": results}, indent=2))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
