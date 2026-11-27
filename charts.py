"""CHARTS: render honest charts from structured chart blocks in report text.

A chart block looks like this in the section markdown:

    ```chart
    type: bar
    title: Market size by segment
    unit: USD billion
    note: Estimate range, 2025, Medium confidence. Basis: ...
    labels: Segment A | Segment B | Segment C
    values: 4.2 | 2.8 | 1.5
    ```

Types: range (low/high), bar, line, funnel, rating (1=Low, 2=Medium, 3=High).
Only numbers already stated in the section text may be charted. If a block
is missing, malformed, or has no usable numbers, no chart is drawn and the
report text is left untouched — a chart is never invented to fill a gap.
"""
import io
import re
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

NAVY = "#1B2A4A"
GOLD = "#B08D3C"
TEAL = "#2E6B6B"
GREEN = "#2E5E3E"
GREY = "#5A606C"
LIGHT_GREY = "#D9DDE3"
PALETTE = [NAVY, GOLD, TEAL, GREEN, "#7A6A3A", GREY]

CHART_TYPES = {"range", "bar", "line", "funnel", "rating"}


def _number(text: str):
    """Extract the first plain number from a cell, or None."""
    cleaned = str(text).replace(",", "").strip()
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _split_list(text: str):
    return [part.strip() for part in str(text).split("|") if part.strip()]


def parse_chart_block(block_text: str):
    """Parse a ```chart fenced block into a spec dict, or None if unusable."""
    fields = {}
    for line in block_text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip().lower()] = value.strip()
    chart_type = fields.get("type", "").lower()
    if chart_type not in CHART_TYPES:
        return None
    labels = _split_list(fields.get("labels", ""))
    if not 2 <= len(labels) <= 8:
        return None
    spec = {
        "type": chart_type,
        "title": fields.get("title", "Chart")[:90],
        "unit": fields.get("unit", "")[:40],
        "note": fields.get("note", "")[:300],
        "labels": labels,
    }
    if chart_type == "range":
        low = [_number(v) for v in _split_list(fields.get("low", ""))]
        high = [_number(v) for v in _split_list(fields.get("high", ""))]
        if len(low) != len(labels) or len(high) != len(labels):
            return None
        if any(v is None for v in low + high):
            return None
        if any(hi < lo for lo, hi in zip(low, high)):
            return None
        spec["low"] = low
        spec["high"] = high
        return spec
    values = [_number(v) for v in _split_list(fields.get("values", ""))]
    if len(values) != len(labels) or any(v is None for v in values):
        return None
    if chart_type == "rating" and any(v not in (1.0, 2.0, 3.0) for v in values):
        return None
    if chart_type in ("bar", "line", "funnel") and any(v < 0 for v in values):
        return None
    spec["values"] = values
    return spec


def _fmt(value: float) -> str:
    if value == int(value):
        return f"{int(value):,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _style_axes(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(LIGHT_GREY)
    ax.spines["bottom"].set_color(LIGHT_GREY)
    ax.tick_params(colors=GREY, labelsize=8.5)
    ax.title.set_color(NAVY)


def render_chart(spec: dict):
    """Render a parsed chart spec to PNG bytes, or None on any failure."""
    try:
        return _render_chart(spec)
    except Exception:
        return None


def _render_chart(spec: dict) -> bytes:
    chart_type = spec["type"]
    labels = [textwrap.fill(label, 26) for label in spec["labels"]]
    unit = spec["unit"]
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    if chart_type == "range":
        low, high = spec["low"], spec["high"]
        y = list(range(len(labels)))[::-1]
        widths = [hi - lo for lo, hi in zip(low, high)]
        ax.barh(y, widths, left=low, height=0.55, color=NAVY, edgecolor=GOLD)
        pad = (max(high) if max(high) > 0 else 1) * 0.02
        for yi, lo, hi in zip(y, low, high):
            ax.text(lo - pad, yi, _fmt(lo), va="center", ha="right",
                    fontsize=8.5, color=NAVY)
            ax.text(hi + pad, yi, _fmt(hi), va="center", ha="left",
                    fontsize=8.5, color=NAVY)
        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.set_xlabel(unit, fontsize=8.5, color=GREY)
        ax.set_xlim(0, max(high) * 1.22 if max(high) > 0 else 1)
        ax.grid(axis="x", color=LIGHT_GREY, linewidth=0.6)
        ax.set_axisbelow(True)
    elif chart_type == "bar":
        values = spec["values"]
        colours = [PALETTE[i % len(PALETTE)] for i in range(len(values))]
        bars = ax.bar(labels, values, color=colours, width=0.58, edgecolor="white")
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                    f" {_fmt(value)}", ha="center", va="bottom",
                    fontsize=8.5, color=NAVY)
        ax.set_ylabel(unit, fontsize=8.5, color=GREY)
        ax.set_ylim(0, max(values) * 1.18 if max(values) > 0 else 1)
        ax.grid(axis="y", color=LIGHT_GREY, linewidth=0.6)
        ax.set_axisbelow(True)
    elif chart_type == "line":
        values = spec["values"]
        ax.plot(labels, values, color=NAVY, linewidth=2.2, marker="o",
                markersize=6, markerfacecolor=GOLD, markeredgecolor=NAVY)
        ax.fill_between(labels, values, color=NAVY, alpha=0.08)
        for label, value in zip(labels, values):
            ax.annotate(_fmt(value), (label, value), textcoords="offset points",
                        xytext=(0, 8), ha="center", fontsize=8.5, color=NAVY)
        ax.set_ylabel(unit, fontsize=8.5, color=GREY)
        lo, hi = min(values), max(values)
        ax.set_ylim(lo - (hi - lo) * 0.25 if hi > lo else lo - 1,
                    hi + (hi - lo) * 0.3 if hi > lo else hi + 1)
        ax.grid(axis="y", color=LIGHT_GREY, linewidth=0.6)
        ax.set_axisbelow(True)
    elif chart_type == "funnel":
        values = spec["values"]
        y = list(range(len(labels)))[::-1]
        ax.barh(y, values, height=0.55, color=PALETTE[: len(values)],
                edgecolor="white")
        for yi, value in zip(y, values):
            ax.text(value, yi, f" {_fmt(value)}", va="center", ha="left",
                    fontsize=9, color=NAVY, fontweight="bold")
        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.set_xlabel(unit, fontsize=8.5, color=GREY)
        ax.set_xlim(0, max(values) * 1.25 if max(values) > 0 else 1)
        ax.grid(axis="x", color=LIGHT_GREY, linewidth=0.6)
        ax.set_axisbelow(True)
    elif chart_type == "rating":
        values = spec["values"]
        rating_colours = {1.0: GREY, 2.0: GOLD, 3.0: NAVY}
        y = list(range(len(labels)))[::-1]
        ax.barh(y, values, height=0.55,
                color=[rating_colours[v] for v in values], edgecolor="white")
        names = {1.0: "Low", 2.0: "Medium", 3.0: "High"}
        for yi, value in zip(y, values):
            ax.text(value + 0.08, yi, names[value], va="center", ha="left",
                    fontsize=8.5, color=NAVY)
        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.set_xticks([1, 2, 3])
        ax.set_xticklabels(["Low", "Medium", "High"])
        ax.set_xlim(0, 3.9)
        ax.grid(axis="x", color=LIGHT_GREY, linewidth=0.6)
        ax.set_axisbelow(True)

    ax.set_title(spec["title"], loc="left", fontsize=11, fontweight="bold", pad=10)
    _style_axes(ax)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def strip_chart_blocks(markdown_text: str) -> str:
    """Replace chart blocks with a one-line note, for the on-screen preview."""
    lines = markdown_text.splitlines()
    out = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "```chart":
            title = "Chart"
            i += 1
            while i < len(lines) and lines[i].strip() != "```":
                if lines[i].strip().lower().startswith("title:"):
                    title = lines[i].split(":", 1)[1].strip()
                i += 1
            i += 1  # closing fence
            out.append(f"*Chart: {title} — see the PDF for the chart.*")
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)
