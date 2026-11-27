"""Competitor & Market Intelligence Portal — ONE COPY PER CLIENT.

The client opens this app, describes their industry and country, ticks the
analyses they want, and gets a 20-25 page PDF report (full selection).
Deploy a separate copy for each paying client (see README.md).
Free resources only: the client pastes their own free Gemini API key.
"""
import os
import streamlit as st

from scout import fetch_site_pages, search_mentions, summarize_competitor, \
    search_market_evidence, discover_competitors
from report_builder import build_report, SECTION_ORDER
from analyst import SECTION_SPECS
from reporter import markdown_to_pdf
from charts import strip_chart_blocks


st.set_page_config(page_title="Market & Competitor Intelligence Portal", layout="wide")

# --- Optional client password: set CLIENT_PASSWORD in the host's Secrets. ---
_required_pw = os.getenv("CLIENT_PASSWORD", "")
if _required_pw and not st.session_state.get("authed", False):
    st.title("Market & Competitor Intelligence Portal")
    _pw = st.text_input("Enter your access password", type="password")
    if st.button("Unlock"):
        if _pw == _required_pw:
            st.session_state["authed"] = True
            st.rerun()
        else:
            st.error("Wrong password — try again.")
    st.stop()

st.title("Market & Competitor Intelligence Portal")
st.caption(
    "Tell us about your market, choose the analyses you want, and get a full "
    "PDF report. Your details never leave this session. Figures in the report "
    "are labelled estimates — verify key figures before making spending decisions."
)

# --- API key: client pastes their own FREE Gemini key (sidebar, session-only) ---
api_key = st.sidebar.text_input(
    "Gemini API key",
    type="password",
    help="Free key: https://aistudio.google.com/apikey — paste it here. It is not stored.",
)
if not api_key:
    api_key = os.getenv("GEMINI_API_KEY", "")
st.sidebar.markdown(
    "No key yet? Get a free one at "
    "[Google AI Studio](https://aistudio.google.com/apikey) — Google account, no card."
)

# ================= 1. About the business =================
st.header("1. About your business and market")
c1, c2 = st.columns(2)
company = c1.text_input("Your company / brand name *", placeholder="e.g. Bright Brew Coffee")
company_website = c2.text_input("Your website (optional)", placeholder="https://…")
industry = c1.text_input(
    "Industry / business sector *",
    placeholder="e.g. Speciality coffee shops, SaaS CRM software, handmade soap",
)
country = c2.text_input("Country of research *", placeholder="e.g. Pakistan, United Kingdom, UAE")
region = c1.text_input("City / region (optional)", placeholder="e.g. Lahore, London, Dubai")
currency = c2.selectbox(
    "Currency for figures",
    ["USD", "GBP", "EUR", "PKR", "AED", "INR", "CAD", "AUD"],
)
offering = st.text_area(
    "What does your business sell?",
    placeholder="e.g. Fresh roasted coffee, brewing equipment, and monthly subscriptions…",
    height=70,
)
target_customer = st.text_area(
    "Who buys from you? (target customer)",
    placeholder="e.g. Office workers aged 25-40 who buy premium coffee daily…",
    height=70,
)

# ================= 2. Competitors =================
st.header("2. Competitors")
st.caption("Name up to 5 competitors. A website helps the report quote real prices and features. "
           "If you leave this blank, tick the box below and the portal will find the main players from public search results.")
find_competitors = st.checkbox(
    "I don't know my main competitors — find them for me from public sources",
    value=False,
)
competitors = []
for i in range(1, 6):
    a, b = st.columns(2)
    name = a.text_input(f"Competitor {i} name", key=f"name{i}")
    url = b.text_input(f"Competitor {i} website", key=f"url{i}", placeholder="https://…")
    if name.strip():
        competitors.append((name.strip(), url.strip()))

# ================= 3. Choose analyses =================
st.header("3. Choose what goes in the report")
st.caption("Tick everything for the full 20–25 page report. Fewer sections = a shorter report.")

MARKET_OPTS = ["Market Size", "Market Growth", "Market Drivers",
               "Market Segmentation", "Consumer Behaviour and Trends"]
COMP_OPTS = ["Competitor Analysis — Products and Features",
             "Competitor Analysis — Pricing Comparison",
             "Competitor Analysis — USP Comparison"]
STRAT_OPTS = ["Strategic Analysis — SWOT Analysis", "Strategic Analysis — PESTLE Analysis",
              "Strategic Analysis — Porter's Five Forces", "Strategic Analysis — Value Chain Analysis"]
SIZE_OPTS = ["TAM / SAM / SOM Analysis"]

_market = st.multiselect("Market overview", MARKET_OPTS, default=MARKET_OPTS)
_comp = st.multiselect("Competitor analysis (features, products, prices and USP)",
                       COMP_OPTS, default=COMP_OPTS)
_strat = st.multiselect("Strategic analysis (Value Chain, SWOT, PESTLE, Porter)",
                        STRAT_OPTS, default=STRAT_OPTS)
_size = st.multiselect("Opportunity sizing", SIZE_OPTS, default=SIZE_OPTS)

# Map display labels back to section keys.
_LABEL_TO_KEY = {}
for _k, (_h, _w, _s) in SECTION_SPECS.items():
    _LABEL_TO_KEY[_h] = _k
selected = [_LABEL_TO_KEY[x] for x in (_market + _comp + _strat + _size)
            if x in _LABEL_TO_KEY]

# ================= 4. Other details =================
st.header("4. Other required details")
purpose = st.text_area(
    "What is this report for? Any key questions you want answered?",
    placeholder="e.g. Should we launch in a second city? Which segment should we target first? …",
    height=80,
)
horizon = st.selectbox(
    "Time horizon for forecasts and SOM",
    ["Next 12 months", "2026–2028", "2026–2030", "Next 3 years", "Next 5 years"],
)
report_title = st.text_input(
    "Report title (optional)",
    placeholder="Leave blank for the standard title",
)
include_action_plan = True  # always included: it closes the report usefully.

# ================= Generate =================
st.divider()
if st.button("Generate PDF report", type="primary"):
    if not api_key:
        st.error("Add your free Gemini API key in the sidebar first.")
        st.stop()
    if not company.strip():
        st.error("Enter your company / brand name.")
        st.stop()
    if not industry.strip() or not country.strip():
        st.error("Enter the industry / business sector and the country of research.")
        st.stop()
    if not selected:
        st.error("Choose at least one analysis above.")
        st.stop()
    needs_competitors = any(k.startswith("competitor_") or k in ("swot", "porter", "value_chain")
                            for k in selected)
    if needs_competitors and not competitors and not find_competitors:
        st.warning("No competitors named. The competitor sections will be based on "
                   "publicly discovered players instead — tick 'find them for me' "
                   "above, or add at least one competitor name.")
        # Continue: discovery below will run anyway when the box is ticked;
        # without it, sections proceed with no profiles and say so honestly.

    brief = {
        "company": company.strip(),
        "company_website": company_website.strip(),
        "industry": industry.strip(),
        "country": country.strip(),
        "region": region.strip(),
        "offering": offering.strip(),
        "target_customer": target_customer.strip(),
        "purpose": purpose.strip(),
        "horizon": horizon,
        "currency": currency,
    }

    # --- Gather market evidence (free web search) ---
    with st.spinner("Gathering public market evidence…"):
        evidence = search_market_evidence(industry.strip(), country.strip())

    # --- Discover competitors if asked and none were named ---
    if not competitors and find_competitors:
        with st.spinner("Finding the main competitors from public sources…"):
            found = discover_competitors(
                api_key, industry.strip(), country.strip(),
                evidence.get("competitors", ""))
            competitors = [(n, u) for n, u in found if n]
            if competitors:
                st.info("Found: " + ", ".join(n for n, _ in competitors))
            else:
                st.warning("No competitors could be identified from public search. "
                           "The report will say so and focus on the market sections.")

    # --- Scout named competitors ---
    profiles = {}
    competitor_urls = []
    if competitors:
        prog = st.progress(0, text="Scouting competitors…")
        for idx, (cname, curl) in enumerate(competitors):
            with st.spinner(f"Scouting {cname} (website + public mentions)…"):
                try:
                    text = fetch_site_pages(curl) if curl.strip() else ""
                    if curl.strip():
                        competitor_urls.append(curl.strip())
                    if not text:
                        # No website (or unreadable): fall back to mentions only.
                        text = "Website not supplied or could not be read."
                    mentions = search_mentions(cname)
                    profiles[cname] = summarize_competitor(api_key, cname, text, mentions)
                except Exception as e:  # noqa: BLE001
                    st.warning(f"Could not scout {cname}: {e}")
            prog.progress((idx + 1) / max(1, len(competitors)),
                          text="Scouting competitors…")
        if not profiles:
            st.warning("No competitor profiles could be built. The report will "
                       "proceed from market evidence and say where competitor "
                       "evidence is missing.")

    # --- Generate the report, one section at a time ---
    status = st.empty()
    bar = st.progress(0)

    def _progress(done, total, label):
        status.text(label)
        bar.progress(done / max(1, total))

    try:
        report_md, _sections, failed = build_report(
            api_key, brief, selected, profiles, competitor_urls, evidence,
            progress=_progress)
    except Exception as e:  # noqa: BLE001
        st.error(f"Report generation failed: {e}")
        st.stop()
    status.text("Building your PDF…")
    bar.progress(1.0)

    title = report_title.strip() or f"Market Research Report — {industry.strip()}"
    subtitle = f"{industry.strip()} in {country.strip()}  |  Market, competitors, strategy and opportunity sizing"
    try:
        pdf_bytes, page_count = markdown_to_pdf(title, report_md,
                                                subtitle=subtitle,
                                                prepared_for=company.strip())
    except Exception as e:  # noqa: BLE001
        st.error(f"PDF build failed: {e}. The report text is shown below — copy it if needed.")
        st.markdown(report_md)
        st.stop()

    st.success(f"Report ready — {page_count} pages"
               + (" (full selection is designed for 20–25 pages; fewer sections = fewer pages)."
                  if len(selected) < len(SECTION_ORDER) else "."))
    if failed:
        st.warning("These sections could not be generated in this run and show a "
                   f"short note instead: {', '.join(failed)}. Re-run to retry them.")
    st.subheader("Report preview")
    st.markdown(strip_chart_blocks(report_md))
    st.download_button(
        "Download PDF report",
        pdf_bytes,
        file_name="market-research-report.pdf",
        mime="application/pdf",
    )
    st.caption(f"{page_count} pages  •  {len(report_md.split()):,} words  •  "
               "Figures are estimates — verify key figures before acting on them.")
