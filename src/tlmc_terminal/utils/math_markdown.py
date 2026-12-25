"""Safe LaTeX-to-Unicode math transcriber and FTS <<...>> snippet highlighter."""

from __future__ import annotations

import re

from rich.text import Text

_LATEX_SYMBOLS: list[tuple[str, str]] = [
    (r"\\mathbb\{N\}", "ℕ"),
    (r"\\mathbb\{Z\}", "ℤ"),
    (r"\\mathbb\{Q\}", "ℚ"),
    (r"\\mathbb\{R\}", "ℝ"),
    (r"\\mathbb\{C\}", "ℂ"),
    (r"\\mathbb\{P\}", "ℙ"),
    (r"\\mathbb\{E\}", "𝔼"),
    (r"\\forall\b", "∀"),
    (r"\\exists\b", "∃"),
    (r"\\notin\b", "∉"),
    (r"\\in\b", "∈"),
    (r"\\subseteq\b", "⊆"),
    (r"\\subset\b", "⊂"),
    (r"\\supseteq\b", "⊇"),
    (r"\\cup\b", "∪"),
    (r"\\cap\b", "∩"),
    (r"\\emptyset\b", "∅"),
    (r"\\leq\b|\\le\b", "≤"),
    (r"\\geq\b|\\ge\b", "≥"),
    (r"\\neq\b|\\ne\b", "≠"),
    (r"\\equiv\b", "≡"),
    (r"\\approx\b", "≈"),
    (r"\\iff\b|\\Longleftrightarrow\b", "⟺"),
    (r"\\implies\b|\\Rightarrow\b", "⟹"),
    (r"\\mapsto\b", "↦"),
    (r"\\to\b|\\rightarrow\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\sum\b", "∑"),
    (r"\\prod\b", "∏"),
    (r"\\int\b", "∫"),
    (r"\\infty\b", "∞"),
    (r"\\pm\b", "±"),
    (r"\\times\b", "×"),
    (r"\\cdot\b", "·"),
    (r"\\sqrt\b", "√"),
    (r"\\partial\b", "∂"),
    (r"\\nabla\b", "∇"),
    (r"\\alpha\b", "α"),
    (r"\\beta\b", "β"),
    (r"\\gamma\b", "γ"),
    (r"\\delta\b", "δ"),
    (r"\\epsilon\b|\\varepsilon\b", "ε"),
    (r"\\theta\b", "θ"),
    (r"\\lambda\b", "λ"),
    (r"\\mu\b", "μ"),
    (r"\\pi\b", "π"),
    (r"\\sigma\b", "σ"),
    (r"\\tau\b", "τ"),
    (r"\\phi\b|\\varphi\b", "φ"),
    (r"\\omega\b", "ω"),
    (r"\\Gamma\b", "Γ"),
    (r"\\Delta\b", "Δ"),
    (r"\\Theta\b", "Θ"),
    (r"\\Lambda\b", "Λ"),
    (r"\\Pi\b", "Π"),
    (r"\\Sigma\b", "Σ"),
    (r"\\Phi\b", "Φ"),
    (r"\\Omega\b", "Ω"),
    (r"\\ldots\b|\\dots\b", "…"),
    (r"\\cdots\b", "⋯"),
]

_SUPERSCRIPTS = str.maketrans("0123456789+-=()nijk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏ")
_SUBSCRIPTS = str.maketrans("0123456789+-=()aeoxhklmnpstij", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼ")

_CODE_FENCE_RE = re.compile(r"(```[\s\S]*?```|`[^`\n]+`)")
_MATH_SPAN_RE = re.compile(r"(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$)")
_FRAC_RE = re.compile(r"\\frac\{([^{}]+)\}\{([^{}]+)\}")
_SUP_RE = re.compile(r"\^\{([0-9+\-=()nijk]+)\}|\^([0-9nijk])")
_SUB_RE = re.compile(r"_\{([0-9+\-=()aeoxhklmnpstij]+)\}|_([0-9aeoxhklmnpstij])")


def _transcribe_math_expr(expr: str) -> str:
    s = expr.strip()
    for _ in range(3):
        next_s = _FRAC_RE.sub(r"(\1)/(\2)", s)
        if next_s == s:
            break
        s = next_s
    for pat, repl in _LATEX_SYMBOLS:
        s = re.sub(re.sub(r"(?<!\\)\\b", r"(?![A-Za-z])", pat), repl, s)
    s = _SUP_RE.sub(lambda m: (m.group(1) or m.group(2)).translate(_SUPERSCRIPTS), s)
    s = _SUB_RE.sub(lambda m: (m.group(1) or m.group(2)).translate(_SUBSCRIPTS), s)
    s = re.sub(r"\\left|\\right", "", s)
    return s


def transcribe_latex_math_in_markdown(markdown_text: str) -> str:
    """Convert inline $...$ and display $$...$$ LaTeX math to Unicode without altering code blocks."""
    parts = _CODE_FENCE_RE.split(markdown_text)
    out: list[str] = []
    for idx, chunk in enumerate(parts):
        if idx % 2 == 1:
            out.append(chunk)
            continue

        def _repl(match: re.Match[str]) -> str:
            raw = match.group(0)
            if raw.startswith("$$") and raw.endswith("$$"):
                body = _transcribe_math_expr(raw[2:-2])
                return f"\n> {body}\n"
            return _transcribe_math_expr(raw[1:-1])

        out.append(_MATH_SPAN_RE.sub(_repl, chunk))
    return "".join(out)


def render_fts_highlighted_text(snippet: str) -> Text:
    """Split PostgreSQL FTS <<...>> markers into highlighted Rich Text without markup injection."""
    result = Text()
    parts = re.split(r"(<<.*?>>)", snippet)
    for part in parts:
        if part.startswith("<<") and part.endswith(">>") and len(part) > 4:
            result.append(part[2:-2], style="bold #fbbf24 on #451a03")
        else:
            result.append(part)
    return result
