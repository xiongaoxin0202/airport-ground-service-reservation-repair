"""Assemble the single-document M21 manuscript with integrated appendices."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
SOURCE = WORK / "source"
TEMPLATE = SOURCE / "Manuscript_M21.template.md"
CALIBRATION = SOURCE / "Appendices_M21_condensed.md"
MAIN_TABLES = json.loads((ROOT / "M21_tables.json").read_text(encoding="utf8"))
APP_TABLES = json.loads((ROOT / "M21_appendix_tables.json").read_text(encoding="utf8"))
SCALING = json.loads((ROOT / "scaling_M21.json").read_text(encoding="utf8"))


def markdown(item):
    caption = f"Table {item['number']}. {item['caption']}" if "number" in item else item["caption"]
    lines = [caption, "", "| " + " | ".join(item["headers"]) + " |",
             "|" + "|".join("---" for _ in item["headers"]) + "|"]
    lines.extend("| " + " | ".join(str(cell) for cell in row) + " |" for row in item["rows"])
    return "\n".join(lines)


def appendix_heading(match):
    number = int(match.group(1))
    letter = chr(ord("A") + number - 1)
    return f"## Appendix {letter}."


def main():
    text = TEMPLATE.read_text(encoding="utf8")
    for item in MAIN_TABLES:
        token = "{{TABLE" + str(item["number"]) + "}}"
        if token not in text:
            raise ValueError("Missing main table token " + token)
        text = text.replace(token, markdown(item))
    overall = SCALING["overall"]
    by_size = SCALING["by_size"]
    slope = SCALING["scaling_slopes"]["pooled"]["runtime_s"]["log2_ols_slope"]
    replacements = {
        "{{SCALING_ABSTRACT}}": (
            f"A repair-enabled scaling study completed {overall['successful_runs']}/{overall['expected_runs']} audited runs "
            f"up to 64 flights, with {overall['repair_acceptance_rate']*100:.2f}% repair acceptance and no audit failures."
        ),
        "{{SCALING_SUMMARY}}": (
            f"Across N=8–64, median engine-loop time changed from {by_size['8']['runtime_s']['p50']:.2f} to "
            f"{by_size['64']['runtime_s']['p50']:.2f} s and the pooled log2(N) slope was {slope:.3f}. "
            f"All {overall['successful_runs']} runs passed the seven declared audits; repair acceptance was "
            f"{overall['repair_acceptance_rate']*100:.2f}% and fallback was {overall['repair_fallback_rate']*100:.2f}%. "
            "The 64-flight scenarios were computationally feasible but highly censored at the six-hour evaluation horizon."
        ),
        "{{SCALING_CONCLUSION}}": (
            f"The repair-enabled scaling study completed {overall['successful_runs']}/{overall['expected_runs']} audited runs "
            "up to 64 flights; the largest scenarios remained computationally feasible but highly censored at six hours."
        ),
        "{{FIG13}}": (
            "![Fig. 13. Repair-enabled scaling on four stands. Panel (a) shows engine-loop time, with observed run ranges. "
            "Panel (b) shows peak dynamic-interval counts and observed ranges. Panel (c) shows mean completed flights by six hours. "
            "Each size uses ten disjoint seed bundles, four cells and two methods. The runtime log2(N) slope is descriptive, not an asymptotic complexity claim.](../03_图表/figures_M21/Fig13_Repair_Scaling.png)"
        ),
    }
    for token, value in replacements.items():
        if token not in text:
            raise ValueError("Missing scaling token " + token)
        text = text.replace(token, value)

    condensed = CALIBRATION.read_text(encoding="utf8")
    combined = text.rstrip() + "\n\n## Appendices\n\n" + condensed.strip() + "\n"
    unresolved = re.findall(r"\{\{[A-Z0-9_]+\}\}", combined)
    if unresolved:
        raise ValueError("Unresolved M21 template token: " + repr(unresolved))
    (SOURCE / "Manuscript_M21.md").write_text(combined, encoding="utf8")
    main_sidecar = [{"caption": f"Table {item['number']}. {item['caption']}",
                     "headers": item["headers"], "rows": item["rows"]} for item in MAIN_TABLES]
    (SOURCE / "Manuscript_M21.md.tables.json").write_text(
        json.dumps(main_sidecar, ensure_ascii=False, indent=2), encoding="utf8")
    (SOURCE / "Manuscript_M21.appendix_tables.json").write_text(
        json.dumps(APP_TABLES, ensure_ascii=False, indent=2), encoding="utf8")
    counts = {
        "main_figures": len(re.findall(r"^!\[Fig\.\s+\d+\.", combined, flags=re.M)),
        "appendix_figures": len(re.findall(r"^!\[Fig\.\s+S\d+\.", combined, flags=re.M)),
        "main_tables": len(re.findall(r"^Table\s+\d+\.", combined, flags=re.M)),
        "appendix_tables": len(re.findall(r"^Table\s+S\d+\.", combined, flags=re.M)),
        "display_equations": len(re.findall(r"^\$\$", combined, flags=re.M)),
    }
    expected = {"main_figures": 13, "appendix_figures": 1, "main_tables": 11,
                "appendix_tables": 5, "display_equations": 8}
    if counts != expected:
        raise ValueError((counts, expected))
    print(json.dumps({"manuscript": str(SOURCE / "Manuscript_M21.md"), **counts}, indent=2))


if __name__ == "__main__":
    main()
