"""Apply conservative mathematical typography to M21 Markdown prose and tables."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "source" / "Manuscript_M21.template.md",
    ROOT / "source" / "Appendices_M21_condensed.md",
]

TOKEN_RE = re.compile(
    r"J_H|N_i|P_i|B_e|q_e\(t\)|f\(i\)|D_f|d_f\^H|d_f|W_k|a_k|b_k|u_j|v_j|"
    r"c_i|s_i|r_i|a_i|s_0|r_0|F_i|r_f|L_i|\u03c0_i|A_i|"
    r"s_i\*|r_i\*|a_i'|a_i\u2032|s\*|r\*|"
    r"\u03bbN_i|\u03bbN|\u03bb=\d+(?:\.\d+)?|10\^-8|10\^\{\-8\}|10\^\u22128|"
    r"(?<![A-Za-z])[FTVKNHQ](?![A-Za-z])|"
    r"(?<![A-Za-z])[\u03bb\u03b4\u03a9\u03c0\u03c4\u03b7\u2113](?![A-Za-z])|"
    r"(?<![A-Za-z])[xyzeghmpt](?![A-Za-z])"
)


def protect(text: str) -> tuple[str, list[str]]:
    saved = []
    pattern = re.compile(r"```.*?```|\$[^$]+\$|https?://[^\s)]+|!\[[^\]]*\]\([^)]*\)|^\[\d+\].*$|^#{1,6} .*$|MH/T|Appendices [A-Z](?: and [A-Z])?", re.S | re.M)

    def repl(match):
        index = len(saved)
        saved.append(match.group(0))
        return f"@@PROTECTED{index}@@"

    return pattern.sub(repl, text), saved


def restore(text: str, saved: list[str]) -> str:
    return re.sub(r"@@PROTECTED(\d+)@@", lambda m: saved[int(m.group(1))], text)


def typography(text: str) -> str:
    protected, saved = protect(text)

    def repl(match):
        token = match.group(0)
        if token in ("s_i*", "r_i*", "s*", "r*"):
            return f"${token[:-1]}^{{*}}$"
        if token in ("a_i'", "a_i\u2032"):
            return "$a_i^{\u2032}$"
        return f"${token}$"

    protected = TOKEN_RE.sub(repl, protected)
    return restore(protected, saved)


def main():
    for path in FILES:
        original = path.read_text(encoding="utf8")
        revised = typography(original)
        path.write_text(revised, encoding="utf8")
        print({"file": path.name, "changed": revised != original,
               "math_spans": len(re.findall(r"\$[^$]+\$", revised))})


if __name__ == "__main__":
    main()
