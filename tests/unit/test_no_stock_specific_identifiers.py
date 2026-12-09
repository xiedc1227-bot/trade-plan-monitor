"""Keep instrument-specific examples out of shipped Python rules."""
import re
from pathlib import Path

_CASE_MARKER = re.compile(
    r"(?<!\d)(?:000833|002240|003043)(?!\d)|BK0968|粤桂|盛新|固态电池|yuegui|shengxin",
    re.IGNORECASE,
)
_SYMBOL = re.compile(r"(?<![A-Za-z0-9])\d{6}\.(?:SH|SZ|BJ)(?![A-Za-z0-9])", re.IGNORECASE)
_MARKET_BENCHMARKS = {
    "000001.SH", "000688.SH", "399001.SZ", "399006.SZ", "399107.SZ", "899050.BJ",
}


def test_source_contains_no_fixed_stock_or_case_concept():
    source = Path(__file__).resolve().parents[2] / "src"
    paths = sorted(source.rglob("*.py"))
    assert paths, "No Python source was scanned"
    violations = []
    for path in paths:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            matched = {token.upper() for token in _SYMBOL.findall(line)} - _MARKET_BENCHMARKS
            matched.update(_CASE_MARKER.findall(line))
            if matched:
                names = ", ".join(sorted(matched))
                violations.append(f"{path.relative_to(source)}:{number}: {names}")
    assert not violations, "\n".join(violations)
