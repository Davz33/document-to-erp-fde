"""Inline SVG and CSS charts for desk screenshots. No JavaScript."""

from __future__ import annotations

from html import escape

PALETTE = {
    "ok": "#1f6b45",
    "warn": "#96590c",
    "bad": "#a11d2d",
    "accent": "#741f2a",
    "alt": "#9a5a12",
    "muted": "#8c7f6b",
}
TRACK = "#e9e0cc"


def donut(
    title: str,
    slices: list[tuple[str, float, str]],
    *,
    center: str = "",
    center_label: str = "",
    note: str = "",
) -> str:
    total = sum(max(value, 0) for _, value, _ in slices) or 1.0
    rings = []
    legend = []
    offset = 25.0
    for label, value, color in slices:
        pct = 100.0 * max(value, 0) / total
        rings.append(
            f'<circle cx="21" cy="21" r="15.915" fill="transparent" '
            f'stroke="{escape(color)}" stroke-width="4.2" '
            f'stroke-dasharray="{pct:.2f} {100 - pct:.2f}" '
            f'stroke-dashoffset="{offset:.2f}"></circle>'
        )
        offset -= pct
        legend.append(
            "<li><span><i class='swatch' style='background:"
            f"{escape(color)}'></i>{escape(label)}</span>"
            f"<b>{int(value) if float(value).is_integer() else f'{value:.2f}'}</b></li>"
        )
    center_svg = ""
    if center:
        center_svg = (
            f'<text class="donut-total" x="21" y="{21.3 if center_label else 21.6}" '
            f'text-anchor="middle">{escape(center)}</text>'
        )
        if center_label:
            center_svg += (
                f'<text class="donut-caption" x="21" y="26.0" '
                f'text-anchor="middle">{escape(center_label)}</text>'
            )
    svg = (
        '<svg class="donut" viewBox="0 0 42 42" role="img" '
        f'aria-label="{escape(title)}">'
        '<circle cx="21" cy="21" r="15.915" fill="transparent" '
        f'stroke="{TRACK}" stroke-width="4.2"></circle>'
        + "".join(rings)
        + center_svg
        + "</svg>"
    )
    note_html = f'<p class="chart-note">{escape(note)}</p>' if note else ""
    return (
        f'<article class="chart-card"><h2>{escape(title)}</h2>{note_html}'
        f'<div class="donut-wrap">{svg}<ul class="legend">{"".join(legend)}</ul></div>'
        "</article>"
    )


def bars(
    title: str,
    rows: list[tuple[str, float, str]],
    unit: str = "",
    *,
    note: str = "",
) -> str:
    peak = max((max(value, 0) for _, value, _ in rows), default=1.0) or 1.0
    items = []
    for label, value, color in rows:
        width = 100.0 * max(value, 0) / peak
        shown = f"{value:,.0f}{unit}" if value >= 10 else f"{value:g}{unit}"
        items.append(
            "<div class='bar-row'>"
            f"<span title='{escape(label)}'>{escape(label)}</span>"
            f"<div class='track'><i style='width:{width:.1f}%;background:{escape(color)}'></i></div>"
            f"<b>{escape(shown)}</b></div>"
        )
    note_html = f'<p class="chart-note">{escape(note)}</p>' if note else ""
    return (
        f'<article class="chart-card"><h2>{escape(title)}</h2>{note_html}'
        f'<div class="bars">{"".join(items)}</div></article>'
    )


def chart_row(left: str, right: str) -> str:
    return f'<section class="charts">{left}{right}</section>'
