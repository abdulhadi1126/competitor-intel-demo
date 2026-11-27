"""SCOUT agent: profiles competitors from their websites + public mentions,
and gathers public web evidence for market research (size, growth, trends).

Free resources only: direct website fetches + DuckDuckGo Lite search (no key).
Gemini (client's own free key) is used only to summarise what was found.
"""
import requests
from bs4 import BeautifulSoup
from google import genai

MODEL = "gemini-3.8-flash"  # if Google retires this one day, change the name here

# Pages worth reading on most business sites, in priority order
CANDIDATE_PATHS = [
    "",
    "/pricing",
    "/about",
    "/features",
    "/plans",
    "/product",
    "/products",
    "/services",
]


def _get_text(url: str, max_chars: int = 8000) -> str:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; CompetitorIntel/0.1)"}
    resp = requests.get(url, headers=headers, timeout=12)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text(separator="\n").splitlines() if line.strip()]
    return "\n".join(lines)[:max_chars]


def fetch_website_text(url: str, max_chars: int = 12000) -> str:
    """Single-page fetch (kept for compatibility)."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return _get_text(url, max_chars)


def fetch_site_pages(url: str) -> str:
    """Fetch homepage + likely sub-pages (pricing, about, features...). Labeled, merged."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    base = url.rstrip("/")
    parts, seen = [], set()
    for path in CANDIDATE_PATHS:
        page_url = base + path
        try:
            text = _get_text(page_url)
            if text and len(text) > 80 and text not in seen:
                seen.add(text)
                label = path.strip("/") or "homepage"
                parts.append(f"--- PAGE: {label} ({page_url}) ---\n{text}")
        except Exception:
            continue  # page doesn't exist or blocked — skip quietly
        if sum(len(p) for p in parts) > 20000:
            break
    return "\n\n".join(parts)[:22000]


def search_web(query: str, max_results: int = 6) -> str:
    """Free web search (DuckDuckGo Lite, no API key). Returns snippet lines."""
    try:
        q = requests.utils.quote(query)
        resp = requests.get(
            f"https://lite.duckduckgo.com/lite/?q={q}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=20,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        out = []
        for r in soup.select(".result-snippet")[:max_results]:
            t = r.get_text(" ", strip=True)
            if t:
                out.append("- " + t)
        return "\n".join(out)
    except Exception:
        return ""


def search_mentions(company_name: str, max_results: int = 6) -> str:
    """Public mentions for one company (reviews / pricing talk / news)."""
    return search_web(f"{company_name} reviews pricing", max_results=max_results)


def search_market_evidence(industry: str, country: str) -> dict:
    """Public snippets for each market-research angle. Keys are short labels."""
    queries = {
        "market size": f"{industry} market size {country}",
        "market growth": f"{industry} market growth forecast {country}",
        "market drivers": f"{industry} market drivers trends {country}",
        "consumer behaviour": f"{industry} consumer behaviour trends {country}",
        "competitors": f"leading {industry} companies {country}",
    }
    evidence = {}
    for label, query in queries.items():
        evidence[label] = search_web(query, max_results=6)
    return evidence


def discover_competitors(api_key: str, industry: str, country: str,
                         evidence: str) -> list:
    """When the client names no competitors, ask Gemini to name the main
    players visible in the public search evidence. Returns [(name, url)]."""
    client = genai.Client(api_key=api_key)
    prompt = (
        f"List up to 5 leading companies in the {industry} sector in {country}, "
        "using ONLY the search evidence below. If a company's website is stated "
        "in the evidence, include it; otherwise leave the website blank. "
        "Do not invent companies. If the evidence names fewer than 5, list only "
        "those. Reply as one line per company: Name | website-or-blank\n\n"
        f"EVIDENCE:\n{evidence or 'none found'}"
    )
    try:
        text = client.models.generate_content(model=MODEL, contents=prompt).text or ""
    except Exception:
        return []
    out = []
    for line in text.splitlines():
        if "|" in line:
            name, url = [p.strip() for p in line.split("|", 1)]
            name = name.strip("-•* ").strip()
            if name and name.lower() not in ("name", "company"):
                out.append((name, url))
    return out[:5]


def summarize_competitor(api_key: str, company_name: str, website_text: str,
                         mentions: str = "") -> str:
    """Turn raw website text + public mentions into a sharp, specific profile."""
    client = genai.Client(api_key=api_key)
    prompt = (
        f'You are a senior market research analyst. Profile "{company_name}" using ONLY the '
        "material below. Be ruthless about specificity.\n\n"
        "STRICT RULES:\n"
        "- Quote EXACT prices, plan names, product names, feature names, and numbers whenever they appear.\n"
        "- NEVER write generic filler like 'strong online presence', 'user-friendly interface', "
        "or 'innovative solutions' — unless the site uses those exact words, and then quote them.\n"
        "- Every strength and weakness must point to something concrete you observed.\n"
        '- If pricing is absent, write "Pricing not listed" and note any signal (free trial, '
        '"contact sales", etc.).\n'
        "- If a product, feature, or price is not in the material, say so — do not guess it.\n\n"
        "Write these sections:\n"
        "1. What they sell — concrete product/service list\n"
        "2. Products and key features — named products, what each does, standout features\n"
        "3. Pricing — exact figures, plan names, currency, or 'not listed'\n"
        "4. Unique selling proposition (USP) — what they claim makes them different, in their words where possible\n"
        "5. Target customer — who specifically, based on site language\n"
        "6. Strengths — 3, each with the evidence you saw\n"
        "7. Weaknesses / gaps — 3, each with the evidence you saw\n"
        "8. Notable claims — striking quotes or promises from the site\n\n"
        f"WEBSITE MATERIAL:\n{website_text}\n\n"
        f"PUBLIC MENTIONS (reviews/news snippets):\n{mentions or 'none found'}"
    )
    return client.models.generate_content(model=MODEL, contents=prompt).text
