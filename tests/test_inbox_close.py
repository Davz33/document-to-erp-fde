"""Inbox HTML opens with an operator close a clerk can scan."""

from document_to_erp.demo_report import render_inbox_html
from document_to_erp.workbench import run_golden_batch


def test_inbox_html_opens_with_operator_close() -> None:
    html = render_inbox_html(run_golden_batch())
    assert 'class="operator-close' in html
    assert "Operator close" in html
    assert "needs a human" in html or "parked for a human" in html
    assert "INV-1007" in html
    close_at = html.find("Operator close")
    inbox_at = html.find('class="inbox-filter"')
    rollup_at = html.find('class="reason-rollup"')
    assert 0 < close_at < inbox_at < rollup_at
    assert ":root {{" not in html
