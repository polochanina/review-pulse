import pandas as pd
import pytest

from reviewpulse import pdf
from reviewpulse.services.ui.views.data import to_csv

MARKDOWN = """# Raport: Zabłocie ⭐

**Zażółć gęślą jaźń** 🎉 and `code` ★★★★★

| Café | Rating |
|---|---|
| **kawa** | 4.9 |

- jeden
- dwa
"""

HAS_FONT = any((pdf.Path(d) / regular).exists() for d, regular, *_ in pdf._FONT_SETS)


@pytest.mark.skipif(not HAS_FONT, reason="no Unicode system font")
def test_pdf_renders_polish_emoji_and_tables_without_fallback(caplog):
    out = pdf.report_to_pdf(MARKDOWN, "Tytuł", warning="Sprawdź liczby")
    assert out.startswith(b"%PDF")
    assert "falling back" not in caplog.text


def test_csv_is_excel_friendly_and_neutralises_formulas():
    out = to_csv(pd.DataFrame({"Review": ["=HYPERLINK(1)", "Świetne"], "n": [-1, 2]}))
    assert out.startswith(b"\xef\xbb\xbf")
    text = out.decode("utf-8-sig")
    assert "'=HYPERLINK(1)" in text and "Świetne" in text and ",-1" in text
