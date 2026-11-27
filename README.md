# Market & Competitor Intelligence Portal — one copy per client (v2)

A self-service market-research portal. Each paying client gets their **own private
copy**: they enter their industry and country, tick the analyses they want, and
get a full PDF report — **20–25 pages when every section is ticked**.

## What the client enters

1. **About the business and market** — company name, website, industry / business
   sector, country of research, city/region, what they sell, target customer, currency.
2. **Competitors** — up to 5 names + websites, or tick *"find them for me"* and the
   portal identifies the main players from public search results.
3. **Analyses to include** (all ticked by default):
   - Market overview: Market Size, Market Growth, Market Drivers, Market
     Segmentation, Consumer Behaviour and Trends
   - Competitor analysis: Products & Features, Pricing Comparison, USP Comparison
     (features, products, prices and USP compared side by side, with real tables)
   - Strategic analysis: SWOT, PESTLE, Porter's Five Forces, Value Chain
   - Opportunity sizing: TAM / SAM / SOM, with the arithmetic shown
4. **Other details** — what the report is for / key questions, time horizon, report title.

Clicking **Generate PDF report** scouts the competitors' live websites and public
mentions, gathers public market evidence, writes each section with Gemini, and
downloads a PDF with a cover page, contents with page numbers, real tables,
charts and visualisations (market-size range, growth trend, segmentation,
pricing comparison, TAM/SAM/SOM funnel, Porter's Five Forces ratings — drawn
only from figures already stated in the report, never invented), an executive
summary, a 30/60/90-day action plan, competitor profiles as an appendix, and
sources/limitations. A full report with charts is typically 25–28 pages. Every market figure is labelled as an
estimate (range, year, confidence) — where no reliable public figure exists,
the report says so and shows how to estimate it instead of inventing a number.

## How it works

1. **Scout** (`scout.py`) — reads each competitor's website (homepage, pricing,
   about, features, plans, products, services) + public mentions, and gathers
   public market evidence by free web search (no key needed)
2. **Analyst** (`analyst.py`) — one Gemini call per selected section, each with
   an explicit structure and word target so the full report reaches 20–25 pages
3. **Report builder** (`report_builder.py`) — assembles the sections in a fixed
   professional order, writes the executive summary and action plan last, and
   keeps the rest of the report if one section fails
4. **Reporter** (`reporter.py`) — turns the report into the PDF (cover, contents,
   tables, charts, headers/footers, page numbers, page count)
5. **Charts** (`charts.py`) — draws the charts from structured chart blocks in
   the section text, in the report's navy/gold style; a chart is skipped if
   its numbers are missing or invalid, rather than invented
5. **App** (`app.py`) — the Streamlit web interface the client uses

## Start here (do this today — all free)

### Step 1 — Get a free Gemini API key
1. Go to https://aistudio.google.com/apikey (Google account, no credit card)
2. Click **Create API key** → copy it. The client pastes their own key in the
   app, so your running cost stays zero.

### Step 2 — Deploy one copy per client (free hosting, browser only)
For each paying client, deploy a **separate** copy on Streamlit Community Cloud
(free, made for Streamlit apps — no Python install needed, everything in the browser):
1. Create a free account at https://github.com
2. New repository (e.g. `competitor-intel-v2`) → **Add file → Upload files** →
   drag in ALL of these: `app.py`, `scout.py`, `analyst.py`, `reporter.py`,
   `report_builder.py`, `charts.py`, `requirements.txt` → Commit changes
3. Go to https://share.streamlit.io → sign in with GitHub → **Create app** →
   pick your repository, branch `main`, main file `app.py` → **Deploy**
4. Once live: open the app → **⋮ menu → Settings → Secrets** → add:
   `GEMINI_API_KEY = "paste-the-key-here"` (use the client's own free key).
   Optionally add `CLIENT_PASSWORD = "pick-a-password"` to lock that client's
   copy — the app will ask for it before opening.
5. Save — the app reboots and is ready to share with that client.

**Already deployed v1?** Open that same repository on GitHub, upload the new
files over the old ones (make sure `report_builder.py` is added — v1 did not
have it), commit, and Streamlit will redeploy automatically. Keep the same
Secrets; nothing else changes.

Each deployment takes ~10 minutes. Client data never mixes because each client
has their own app + password.

### Step 3 — Test it (optional, on your own computer)
Install Python 3.10+ from python.org (on Windows, tick **"Add python.exe to PATH"**),
then:
```bash
cd competitor-intel
pip install -r requirements.txt
streamlit run app.py
```
Your browser opens at http://localhost:8501. Paste your key in the sidebar,
enter an industry + country + 1–2 real competitor websites, tick everything,
hit **Generate PDF report**.

### Step 4 — Sell it
- **Demo:** on a sales call, run the tool live on the prospect's *actual*
  industry, country, and competitors
- **Price:** setup fee ($200–500) + monthly ($50–150) for hosting, updates, monitoring;
  a one-off 20–25 page report is $250–$400 (see SELLING_PACK.md)
- **Deliverable per client:** their private link + a 5-minute walkthrough

## Costs
$0 to build and demo. Each full report is a handful of Gemini free-tier calls —
one client's monthly fee covers thousands of runs. The client brings their own
free key, so there is no per-report cost to pass on.

## Roadmap (after first client)
- **Monitor agent:** re-run weekly, email the client when a competitor changes pricing
- Review-sentiment analysis (Google reviews / Trustpilot)
- Save past reports so clients can track competitors over time
