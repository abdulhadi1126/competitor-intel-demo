"""REPORT BUILDER: assembles the full 20-25 page report.

Order: Executive Summary (written last, placed first) -> Methodology ->
selected sections in a fixed professional order -> Action Plan ->
Competitor Profiles appendix -> Sources, Limitations & Next Research.
Sections are generated one Gemini call at a time so a failure in one
section never loses the rest of the report.
"""
from analyst import SECTION_SPECS, generate_section, generate_executive_summary, generate_action_plan

# Fixed professional order, regardless of the order the client ticked boxes.
SECTION_ORDER = [
    "market_size",
    "market_growth",
    "market_drivers",
    "market_segmentation",
    "consumer_behaviour",
    "competitor_products",
    "competitor_pricing",
    "competitor_usp",
    "swot",
    "pestle",
    "porter",
    "value_chain",
    "tam_sam_som",
]

GROUP_TITLES = {
    "market_size": "1. Market Overview",
    "competitor_products": "2. Competitor Analysis",
    "swot": "3. Strategic Analysis",
    "tam_sam_som": "4. Opportunity Sizing",
}


def methodology_text(brief: dict, competitor_names: list, evidence_labels: list) -> str:
    comps = ", ".join(competitor_names) if competitor_names else "None named by the client"
    return f"""## Methodology and How to Read This Report

### What this report is
This report answers the client's brief for the **{brief.get('industry', '')}** sector in **{brief.get('country', '')}**{f", {brief['region']}" if brief.get('region') else ""}. It was prepared for **{brief.get('company', '')}**{f" ({brief['company_website']})" if brief.get('company_website') else ""}. Time horizon: {brief.get('horizon', '')}. Figures are shown in {brief.get('currency', 'USD')} where a currency applies.

### How it was researched
1. **Competitor websites were read directly.** For each named competitor, the homepage and the pricing, about, features, plans, product and services pages were fetched and summarised from what they actually say. Competitors covered: {comps}.
2. **Public web evidence was gathered.** Free web searches were run for market size, growth, drivers, consumer behaviour, and leading companies in this sector and country. The snippets found are listed in the Sources section and were treated as leads to check, not as proof on their own.
3. **AI analysis, human check still needed.** The analysis was drafted with Gemini (free tier) from the evidence above. It is a research draft: figures, prices, and claims that will drive spending decisions must be verified against the original source before use. See Limitations below.

### How to read the figures
- Every market figure is an **estimate**. It is shown as a range, with the year, what it covers, and a confidence level (High / Medium / Low).
- **High** means several public sources agree. **Medium** means limited or partly conflicting evidence. **Low** means a reasoned estimate from the evidence available, or a bottom-up calculation the reader can re-run.
- Where no reliable public figure was found, the report says so and gives the calculation to estimate it, instead of inventing a number.
- Competitor prices and features are quoted only where the competitor's own site or a public mention states them. "Pricing not listed" means exactly that — the price was not found, not that it is free or cheap.

### What was asked for
Report purpose / key questions: {brief.get('purpose', '') or 'Not specified.'} Target customer: {brief.get('target_customer', '') or 'Not specified.'} What the business sells: {brief.get('offering', '') or 'Not specified.'}
"""


def sources_text(brief: dict, competitor_urls: list, evidence: dict) -> str:
    lines = [
        "## Sources, Limitations and Next Research",
        "",
        "### Sources used",
        "",
        "Competitor websites read directly (homepage plus pricing / about / features / plans / product / services pages where available):",
        "",
    ]
    if competitor_urls:
        lines += [f"- {u}" for u in competitor_urls]
    else:
        lines.append("- None — no competitor websites were supplied or discovered.")
    lines += [
        "",
        "Public web searches run (DuckDuckGo, free, no key). Snippets found:",
        "",
    ]
    for label, text in evidence.items():
        lines.append(f"**{label.title()}:**")
        lines.append("")
        if text.strip():
            lines.append(text.strip())
        else:
            lines.append("No snippets returned for this search.")
        lines.append("")
    lines += [
        "### Limitations — read before acting on this report",
        "",
        "- AI-drafted from public material available at the time of writing. Websites change; prices, features, and claims must be re-checked on the live site before quoting them to anyone.",
        "- Market-size and growth figures are estimates from public sources of varying quality. They show the shape and scale of the opportunity; they are not audited financial data.",
        "- Private companies rarely publish full financials. Where a figure could not be verified, the report says so rather than filling the gap.",
        "- This report does not replace legal, tax, or financial advice for the country of research. PESTLE legal and regulatory points must be confirmed with a qualified local adviser before decisions that depend on them.",
        "",
        "### Next research to commission or do first",
        "",
        "1. Re-check every competitor price and feature quoted here on the live website and save dated screenshots.",
        "2. Talk to 5-10 real customers in the target segment and test the recommended segment and USP against what they actually say.",
        "3. Verify the TAM / SAM / SOM assumptions with one bottom-up count (real customer list, real average spend) before budgeting against them.",
        "4. Confirm the top 3 PESTLE legal/regulatory factors with a local source.",
        "",
        "---",
        "",
        f"Prepared for {brief.get('company', '')} — {brief.get('industry', '')}, {brief.get('country', '')}. "
        "Figures are estimates unless stated otherwise. Verify key figures before making spending decisions.",
    ]
    return "\n".join(lines)


def build_report(api_key: str, brief: dict, selected: list, profiles: dict,
                 competitor_urls: list, evidence: dict, progress=None) -> tuple:
    """Returns (full_markdown, sections_markdown_list, failed_keys).

    progress(done, total, label) is called after each step, if supplied.
    """
    ordered = [k for k in SECTION_ORDER if k in selected]
    profiles_text = "\n\n---\n\n".join(
        f"### {name}\n{prof}" for name, prof in profiles.items()
    )
    evidence_text = "\n\n".join(
        f"[{label}] {text}" for label, text in evidence.items() if text.strip()
    )

    sections = []
    failed = []
    total_steps = len(ordered) + 2  # sections + summary + action plan
    done = 0
    for key in ordered:
        heading = SECTION_SPECS[key][0]
        if progress:
            progress(done, total_steps, f"Writing: {heading}…")
        try:
            sections.append(generate_section(api_key, key, brief, profiles_text, evidence_text))
        except Exception as e:  # noqa: BLE001 — keep the rest of the report
            failed.append(key)
            sections.append(
                f"## {heading}\n\nThis section could not be generated in this run ({e}). "
                "Please re-run the report. The other sections below are complete."
            )
        done += 1

    sections_text = "\n\n".join(sections)

    if progress:
        progress(done, total_steps, "Writing: Executive Summary…")
    try:
        summary = generate_executive_summary(api_key, brief, sections_text)
    except Exception as e:  # noqa: BLE001
        failed.append("executive_summary")
        summary = (
            "## Executive Summary\n\nThe Executive Summary could not be generated "
            f"in this run ({e}). Please read the sections below, which are complete."
        )
    done += 1

    if progress:
        progress(done, total_steps, "Writing: Action Plan…")
    try:
        action_plan = generate_action_plan(api_key, brief, sections_text)
    except Exception as e:  # noqa: BLE001
        failed.append("action_plan")
        action_plan = (
            "## Recommended Action Plan — Next 30 / 60 / 90 Days\n\n"
            f"This section could not be generated in this run ({e}). "
            "The findings in the sections above still stand; re-run to add the plan."
        )
    done += 1
    if progress:
        progress(done, total_steps, "Assembling report…")

    methodology = methodology_text(
        brief, list(profiles.keys()), list(evidence.keys())
    )
    appendix = ""
    if profiles:
        appendix = "\n\n# Appendix: Competitor Profiles (Evidence)\n\n" + "\n\n---\n\n".join(
            f"## {name}\n\n{prof}" for name, prof in profiles.items()
        )
    sources = sources_text(brief, competitor_urls, evidence)

    full = "\n\n".join(
        part for part in [summary, methodology, sections_text, action_plan, appendix, sources]
        if part.strip()
    )
    return full, sections, failed
