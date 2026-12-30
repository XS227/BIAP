"""QA round 1 (#187): a damaged PDF is a 422 with a plain message, never a 500."""
import pytest
from global_markets.smb import importer


@pytest.mark.parametrize("blob", [b"%PDF-1.4 truncated", b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n", b"%PDF-" + b"\x00" * 50])
def test_damaged_pdf_is_rejected_with_a_message(blob):
    with pytest.raises(importer.ImportRejected) as e:
        importer.extract_pdf(blob)
    assert "PDF" in str(e.value)
