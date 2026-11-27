"""ANALYST agent: writes each report section from scouted evidence.

One Gemini call per selected section, each with an explicit word target and
structure, so a full report reaches 20-25 PDF pages instead of a short summary.
Every section must label figures honestly: ranges, year, basis and confidence
— never a single invented figure presented as fact.
"""
from google import genai

MODEL = "gemini-3.8-flash"  # if Google retires this one day, change the name here

HONESTY_RULES = """
HONESTY RULES (apply to every figure and claim):
- Ground every claim in the evidence supplied. Cite the concrete evidence (price, feature, quote, search snippet).
- Market figures are ESTIMATES. Give a RANGE, the year it refers to, what it covers, and a confidence level (High / Medium / Low).
- If no reliable public figure was found, say so plainly ("No reliable public figure found") and give the bottom-up way the reader can estimate it themselves (customers x average spend, or similar) instead of inventing a number.
- Never present a rounded guess as an exact fact. Never write generic filler ("strong presence", "innovative solutions") unless you quote the source saying it.
- If two competitors look identical on some dimension, say so plainly instead of inventing differences.
- End the section with a short "What this means for {client}" paragraph naming one concrete implication.
"""

# Sections that carry a chart. The chart block is appended at the end of the
# section and drawn into the PDF; it must reuse ONLY numbers already stated
# in the section text. If no reliable numbers exist, omit the block entirely.
CHART_SPECS = {
    "market_size": (
        "type: range. Chart the size estimate as a range bar: one row per "
        "split/category in your size table, 'low' and 'high' set to that row's "
        "range bounds, in the same unit as the table."
    ),
    "market_growth": (
        "type: line. Chart growth over time: 'labels' are the years or periods "
        "in your growth discussion, 'values' are the growth rates for those "
        "periods, 'unit' is the rate unit (e.g. '% per year'). Only chart "
        "periods for which a rate is actually stated in the text."
    ),
    "market_segmentation": (
        "type: bar. Chart segment sizes: 'labels' are the segment names, "
        "'values' are the estimated size of each segment in the same unit "
        "and currency as your segmentation tables. Only chart segments with "
        "a stated size estimate."
    ),
    "competitor_pricing": (
        "type: bar. Chart listed prices only: 'labels' are competitor names, "
        "'values' are their stated prices in the same currency and billing "
        "period, 'unit' names that currency and period. Include ONLY "
        "competitors whose price is actually listed; omit the whole chart "
        "if fewer than two competitors have a listed price."
    ),
    "porter": (
        "type: rating. Chart the five forces: 'labels' are the five force "
        "names, 'values' are 1 for Low, 2 for Medium, 3 for High, exactly "
        "matching the rating given for each force in the text."
    ),
    "tam_sam_som": (
        "type: funnel. Chart TAM, SAM and SOM: 'labels' are TAM | SAM | SOM, "
        "'values' are the midpoint of each level's estimate range in the "
        "chosen currency, 'unit' names that currency. The note must state "
        "that values are range midpoints and repeat the ranges, year, "
        "basis and confidence from the sizing table."
    ),
}

CHART_BLOCK_RULES = """
CHART RULES (only for sections with a chart instruction below):
- Append ONE fenced block at the very end of the section, exactly in this form:
```chart
type: <type from the chart instruction>
title: <short chart title>
unit: <unit, e.g. USD billion, or % per year>
note: <year, range or basis, and confidence — the same wording as in the text>
labels: <item 1> | <item 2> | <item 3>
values: <number> | <number> | <number>
```
For a 'range' chart use 'low:' and 'high:' lines instead of 'values:'.
- Use ONLY numbers already stated in this section, in the same unit. Never
  add a new figure for the chart, never round a range into a single exact
  fact, and never chart a figure the text calls unreliable or missing.
- Plain numbers only in values/low/high (no currency symbols, commas, or %
  signs). Labels are short: 4 words at most. Use 2 to 6 items.
- If the section has no reliable numbers for the chart, OMIT the block
  entirely and say so in the text instead.
"""

# key -> (heading, word target, structure prompt)
SECTION_SPECS = {
    "market_size": (
        "Market Size",
        650,
        "1) What 'the market' means here (definition and boundaries: what is included and excluded). "
        "2) Current size as a range with year, currency and coverage, in a table (Estimate | Year | Coverage | Confidence | Basis). "
        "3) How the estimate was reached and why ranges differ between sources. "
        "4) Size by the most useful split available (by product, customer type, or region within the country). "
        "5) What the size means in plain terms for a business of the reader's scale.",
    ),
    "market_growth": (
        "Market Growth",
        600,
        "1) Growth rate as a range (CAGR or year-on-year) with the period it covers, in a table with confidence and basis. "
        "2) How growth has changed over recent years and what is expected next, with the assumptions behind the forecast. "
        "3) Which parts of the market are growing fastest and which are flat or shrinking, and why. "
        "4) Risks to the forecast (what would make growth slower or faster). "
        "5) What growth at this pace means for timing: enter now, wait, or grow gradually.",
    ),
    "market_drivers": (
        "Market Drivers",
        600,
        "1) The 5-7 strongest forces driving demand in this market, each with its own subheading, evidence, and how strong the force is. "
        "2) A summary table (Driver | Direction | Strength | Evidence | Who it helps most). "
        "3) Forces holding the market back (restraints) with the same evidence standard. "
        "4) Which drivers the reader can actually ride (practical ways to benefit) and which they cannot control. "
        "5) Drivers to watch over the next 12-24 months.",
    ),
    "market_segmentation": (
        "Market Segmentation",
        650,
        "1) Segment the market in at least 3 useful ways (e.g. by customer type, by product/service type, by price level, by geography within the country). "
        "2) A table for each segmentation: segment, who is in it, what they need, how big / attractive it looks, confidence. "
        "3) The most attractive segment(s) for the reader's business and why, and the segment(s) to avoid or leave for later. "
        "4) How segments differ in buying behaviour, price sensitivity, and what wins them over. "
        "5) A recommended focus segment with the reasoning stated plainly.",
    ),
    "consumer_behaviour": (
        "Consumer Behaviour and Trends",
        650,
        "1) How customers in this market actually decide and buy: the journey from first need to purchase and repeat purchase. "
        "2) The 5-7 trends changing what customers want right now, each with evidence and a concrete example. "
        "3) A table (Trend | Evidence | Who it affects most | Opportunity or threat). "
        "4) Price sensitivity, loyalty, and switching behaviour: what makes customers stay, leave, or pay more. "
        "5) Practical implications: what to offer, how to talk about it, and where customers look first.",
    ),
    "competitor_products": (
        "Competitor Analysis — Products and Features",
        650,
        "1) A comparison table: Competitor | Main products/services | Standout features | Notable gaps. Use ONLY named products and features from the profiles; write 'Not stated on site' where the profile has nothing. "
        "2) Product-by-product commentary: what each competitor does best and where its range is thin. "
        "3) Feature patterns across the market: which features everyone offers, which only one offers, and which nobody offers well. "
        "4) The feature or product gap that is most open for the reader. "
        "5) What the reader should build, copy, or deliberately not copy, with reasons.",
    ),
    "competitor_pricing": (
        "Competitor Analysis — Pricing Comparison",
        600,
        "1) A pricing comparison table: Competitor | Plans/tiers | Price (exact, with currency) | What is included | Free trial / contact-sales signal. Write 'Pricing not listed' where it is not listed — never guess a price. "
        "2) How pricing is structured across the market (per month, per user, one-off, tiered, hidden) and what that tells you. "
        "3) Who is cheapest, who is premium, and what each side gives up or gains for that position. "
        "4) Hidden costs, minimum commitments, or discount signals found in the evidence. "
        "5) A recommended pricing position for the reader with the reasoning and the risk of each alternative.",
    ),
    "competitor_usp": (
        "Competitor Analysis — USP Comparison",
        600,
        "1) A USP table: Competitor | Claimed USP (in their words where possible) | Evidence backing it | How believable it is | Who it appeals to. "
        "2) Which USPs are genuinely different and which are the same claim in different words. "
        "3) How each competitor positions itself (premium, cheapest, fastest, most specialist, easiest) and whether the evidence supports it. "
        "4) The positioning space that is still free or weakly claimed. "
        "5) A recommended USP and positioning statement for the reader, written as a draft they can use, plus what proof they would need to make it believable.",
    ),
    "swot": (
        "Strategic Analysis — SWOT Analysis",
        650,
        "1) A SWOT table for the reader's business (Strengths | Weaknesses | Opportunities | Threats), 5-7 items per box, each tied to evidence from the competitor profiles or market evidence — not generic claims. "
        "2) Each box expanded in prose: why each item matters and how strong the evidence is. "
        "3) SO / WO / ST / WT combinations: the 4 most useful strategies that pair a strength or weakness with an opportunity or threat. "
        "4) The single biggest strength to build on and the single biggest weakness to fix first. "
        "5) What would change this SWOT in 12 months.",
    ),
    "pestle": (
        "Strategic Analysis — PESTLE Analysis",
        700,
        "1) Six subsections — Political, Economic, Social, Technological, Legal, Environmental — each with 3-5 specific factors for THIS industry in THIS country, with evidence or a clear 'no strong evidence found' note. "
        "2) A summary table (Factor | PESTLE letter | Impact | Likelihood | What to do about it). "
        "3) The 3 factors with the highest combined impact and likelihood, explained in depth. "
        "4) Factors that are often listed generically but do NOT matter much here, and why. "
        "5) Early-warning signs to watch for each high-impact factor.",
    ),
    "porter": (
        "Strategic Analysis — Porter's Five Forces",
        700,
        "1) Five subsections — Threat of new entrants, Bargaining power of buyers, Bargaining power of suppliers, Threat of substitutes, Competitive rivalry — each rated High / Medium / Low with evidence and reasoning, naming real competitors or substitute types where the evidence allows. "
        "2) A summary table (Force | Rating | Evidence | Implication). "
        "3) Which force squeezes profit most in this market and why. "
        "4) How the reader can weaken the strongest force (practical moves, not slogans). "
        "5) Overall attractiveness of the market for a new or growing business, stated honestly with the downsides included.",
    ),
    "value_chain": (
        "Strategic Analysis — Value Chain Analysis",
        650,
        "1) Map the value chain for this industry in this country: primary activities (inbound, operations, outbound, marketing & sales, service) and support activities (infrastructure, people, technology, procurement), each described with what it actually involves here. "
        "2) A table (Activity | What happens | Where value is created | Where cost or risk concentrates | Competitor evidence). "
        "3) Where competitors create their edge in the chain and where they are weak. "
        "4) The 2-3 links where the reader can create the most value or cut the most cost, with concrete actions. "
        "5) Activities to do in-house, partner for, or outsource, with reasons.",
    ),
    "tam_sam_som": (
        "TAM / SAM / SOM Analysis",
        700,
        "1) Definitions in plain language: TAM (everyone who could buy), SAM (the part the reader can realistically serve: country, segment, channel), SOM (the share the reader can realistically win in the chosen horizon). "
        "2) A sizing table (Level | Definition used here | Estimate range in the chosen currency | Year | Basis and assumptions | Confidence). Show the arithmetic: e.g. customers x average spend, with each assumption stated. "
        "3) The full calculation step by step, so the reader can change any assumption and re-run it. Include a worked bottom-up check (not only a top-down percentage). "
        "4) What would have to be true for the SOM to be reached (customers, price, conversion, capacity). "
        "5) Honest limits: what this sizing does NOT prove, and the first 3 facts to verify before spending money on the back of it.",
    ),
}


def _generate(api_key: str, prompt: str) -> str:
    client = genai.Client(api_key=api_key)
    return client.models.generate_content(model=MODEL, contents=prompt).text or ""


def brief_text(brief: dict) -> str:
    return (
        f"Client / company: {brief.get('company', '')}\n"
        f"Company website: {brief.get('company_website', '') or 'not given'}\n"
        f"Industry / sector: {brief.get('industry', '')}\n"
        f"Country of research: {brief.get('country', '')}\n"
        f"City / region: {brief.get('region', '') or 'not given'}\n"
        f"What the business sells: {brief.get('offering', '') or 'not given'}\n"
        f"Target customer: {brief.get('target_customer', '') or 'not given'}\n"
        f"Report purpose / key questions: {brief.get('purpose', '') or 'not given'}\n"
        f"Time horizon: {brief.get('horizon', '')}\n"
        f"Currency for figures: {brief.get('currency', 'USD')}"
    )


def generate_section(api_key: str, key: str, brief: dict, profiles_text: str,
                     evidence_text: str) -> str:
    """Generate one report section. Returns markdown starting with ## heading."""
    heading, word_target, structure = SECTION_SPECS[key]
    client = brief.get("company", "the reader's business")
    prompt = (
        f"You are a senior market research analyst writing a professional market "
        f"research report for {client} about the {brief.get('industry', '')} sector "
        f"in {brief.get('country', '')}.\n\n"
        f"BRIEF:\n{brief_text(brief)}\n\n"
        f"COMPETITOR PROFILES (evidence from competitors' own websites and public mentions):\n"
        f"{profiles_text or 'No competitor profiles were supplied.'}\n\n"
        f"PUBLIC MARKET EVIDENCE (web search snippets — treat as leads, not proof):\n"
        f"{evidence_text or 'No public search evidence was found.'}\n\n"
        f"Write the section titled '## {heading}'. Target about {word_target} words. "
        f"Use markdown headings (### for subsections), bullet lists, and at least one "
        f"markdown table where the structure below calls for one.\n\n"
        f"STRUCTURE TO FOLLOW:\n{structure}\n\n"
        f"{HONESTY_RULES.format(client=client)}"
    )
    if key in CHART_SPECS:
        prompt += (
            f"\n\n{CHART_BLOCK_RULES}\n"
            f"CHART FOR THIS SECTION: {CHART_SPECS[key]}\n"
        )
    text = _generate(api_key, prompt)
    if not text.strip().startswith("##"):
        text = f"## {heading}\n\n" + text
    return text


def compare(api_key: str, client_company: str, profiles: dict, analyses: list) -> str:
    """Kept for compatibility with v1: a short comparison from profiles only."""
    joined = "\n\n---\n\n".join(f"## {name}\n{prof}" for name, prof in profiles.items())
    wants = ", ".join(analyses) if analyses else "general comparison"
    prompt = (
        f'You are a senior market research analyst writing for "{client_company}".\n\n'
        f"Competitor profiles:\n{joined}\n\n"
        f"Write a comparison covering: {wants}.\n\n"
        "STRICT RULES:\n"
        "- Ground EVERY claim in the profiles above — cite the concrete evidence (price, feature, quote).\n"
        "- The comparison table must contain concrete values, never adjectives "
        "(bad: 'affordable'; good: '$29/mo starter plan').\n"
        "- No generic advice like 'improve marketing'. Each opportunity must name the SPECIFIC gap "
        "and WHICH competitor leaves it open.\n"
        "- If two competitors look identical on some dimension, say so plainly instead of inventing differences.\n\n"
        "Include:\n"
        "- A markdown comparison table (Company | What they sell | Pricing | Key strength | Key weakness)\n"
        f"- 3 concrete opportunities for {client_company}, each tied to an observed gap\n"
        "- 3 specific threats to watch, each tied to an observed competitor move\n"
    )
    return _generate(api_key, prompt)


def generate_executive_summary(api_key: str, brief: dict, sections_text: str) -> str:
    prompt = (
        f"You are a senior market research analyst. Write the Executive Summary for a "
        f"market research report for {brief.get('company', '')} about the "
        f"{brief.get('industry', '')} sector in {brief.get('country', '')}.\n\n"
        f"BRIEF:\n{brief_text(brief)}\n\n"
        "SECTIONS ALREADY WRITTEN (summarise these — do not invent new figures):\n"
        f"{sections_text[:12000]}\n\n"
        "Write '## Executive Summary' of about 550 words: the market in one paragraph; "
        "a key-findings table (Finding | Evidence | Confidence); the 5 most important "
        "findings in prose; the 5 recommended actions in order of priority; and the "
        "single biggest risk if the reader does nothing. Label every figure as an estimate "
        "with its range and confidence where the sections do. Do not add figures that are "
        "not in the sections above."
    )
    text = _generate(api_key, prompt)
    if not text.strip().startswith("##"):
        text = "## Executive Summary\n\n" + text
    return text


def generate_action_plan(api_key: str, brief: dict, sections_text: str) -> str:
    prompt = (
        f"You are a senior market research analyst. Write a practical action plan for "
        f"{brief.get('company', '')} ({brief.get('industry', '')} in {brief.get('country', '')}) "
        f"based ONLY on the report sections below.\n\n"
        f"BRIEF:\n{brief_text(brief)}\n\n"
        f"SECTIONS:\n{sections_text[:10000]}\n\n"
        "Write '## Recommended Action Plan — Next 30 / 60 / 90 Days' of about 450 words: "
        "a table (Timeframe | Action | Owner / role | How success is measured | Evidence it rests on) "
        "with 4-5 actions per period, then short prose on what to verify first, what to stop "
        "doing, and what would make the plan change. Every action must trace to a finding in "
        "the sections — no generic advice."
    )
    text = _generate(api_key, prompt)
    if not text.strip().startswith("##"):
        text = "## Recommended Action Plan — Next 30 / 60 / 90 Days\n\n" + text
    return text
