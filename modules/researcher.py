"""
Company Research Module
Scrapes a prospect's website and uses OpenAI to analyze growth gaps.
"""

import requests
from bs4 import BeautifulSoup
from openai import OpenAI
from rich.console import Console

console = Console()


def scrape_website(url: str) -> dict:
    """
    Scrape a website and extract key information.
    Returns a dict with title, description, headings, text, and social links.
    """
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }
        response = requests.get(url, headers=headers, timeout=15, allow_redirects=True)
        response.raise_for_status()
    except requests.RequestException as e:
        console.print(f"[yellow]! Could not scrape {url}: {e}[/yellow]")
        return {
            "url": url,
            "title": "",
            "description": "",
            "headings": [],
            "text": "",
            "social_links": [],
            "error": str(e),
        }

    soup = BeautifulSoup(response.text, "html.parser")

    # Remove script and style elements
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    # Extract key elements
    title = soup.title.string.strip() if soup.title and soup.title.string else ""

    meta_desc = ""
    meta_tag = soup.find("meta", attrs={"name": "description"})
    if meta_tag and meta_tag.get("content"):
        meta_desc = meta_tag["content"].strip()

    headings = []
    for h in soup.find_all(["h1", "h2", "h3"], limit=20):
        text = h.get_text(strip=True)
        if text:
            headings.append(f"{h.name}: {text}")

    # Get visible text (limited)
    body_text = soup.get_text(separator="\n", strip=True)
    body_text = body_text[:3000]

    # Find social media links
    social_domains = [
        "facebook.com", "twitter.com", "x.com", "linkedin.com",
        "instagram.com", "youtube.com", "tiktok.com",
    ]
    social_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        for domain in social_domains:
            if domain in href:
                social_links.append(href)
                break

    return {
        "url": url,
        "title": title,
        "description": meta_desc,
        "headings": headings,
        "text": body_text,
        "social_links": list(set(social_links)),
        "error": None,
    }


def search_company(query: str, api_key: str) -> dict:
    """
    Search for a company using SearchApi.io (Google Search).
    Returns a dict with organic results and snippets.
    """
    if not api_key:
        return {"error": "Missing SearchAPI key"}

    url = "https://www.searchapi.io/api/v1/search"
    params = {
        "engine": "google",
        "q": query,
        "api_key": api_key,
        "num": 5
    }

    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
        
        organic = data.get("organic_results", [])
        results = []
        for res in organic[:3]:
            results.append({
                "title": res.get("title", ""),
                "link": res.get("link", ""),
                "snippet": res.get("snippet", "")
            })
            
        return {
            "results": results,
            "found_website": results[0]["link"] if results else None,
            "error": None
        }
    except Exception as e:
        console.print(f"[yellow]! Search failed: {e}[/yellow]")
        return {"error": str(e), "results": [], "found_website": None}


def analyze_company(
    prospect: dict,
    website_data: dict,
    api_key: str,
    search_data: dict = None,
) -> dict:
    """
    Use OpenAI to analyze the company and identify growth gaps.
    Returns a structured analysis dict.
    """
    client = OpenAI(api_key=api_key)

    search_context = ""
    if search_data and search_data.get("results"):
        search_context = "\nSEARCH RESULTS:\n"
        for res in search_data["results"]:
            search_context += f"- {res['title']}: {res['snippet']} ({res['link']})\n"

    prompt = f"""You are a senior B2B growth strategist at Growtheder, a growth-led digital agency.

Analyze this company and identify growth opportunities.

COMPANY INFO:
- Name: {prospect.get('Company Name', 'Unknown')}
- Website: {prospect.get('Website', 'N/A')}
- Industry: {prospect.get('Industry', 'N/A')}
- Contact: {prospect.get('Person Name', 'N/A')}
- Notes: {prospect.get('Other Notes', '')}
{search_context}
WEBSITE DATA:
- Title: {website_data.get('title', 'N/A')}
- Meta Description: {website_data.get('description', 'N/A')}
- Key Headings: {'; '.join(website_data.get('headings', [])[:10])}
- Social Presence: {', '.join(website_data.get('social_links', [])) or 'None found'}
- Page Content Summary: {website_data.get('text', 'Could not extract')[:2000]}
{f"- Website Error: {website_data['error']}" if website_data.get('error') else ''}

Provide your analysis in this exact format (keep each section brief, 1-3 sentences):

WHAT_THEY_DO: [What the company does and who they serve]
TARGET_AUDIENCE: [Their ideal customer/client]
GROWTH_GAP_1: [First specific growth problem with evidence]
GROWTH_GAP_2: [Second specific growth problem with evidence]
MEASURABLE_OPPORTUNITY: [A specific metric they could improve, e.g. "increase organic traffic by 40%"]
WHY_LOSING_CUSTOMERS: [Why they might be losing potential customers right now]
PERSONALIZED_OBSERVATION: [A specific, relevant observation about their business — NOT a generic compliment]
RECOMMENDED_SERVICE: [Which Growtheder service would help them most: Lead Generation, SEO, Paid Ads, Website Design, Automation, Social Media, or Branding]
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )
        text = response.choices[0].message.content

        # Parse the structured response
        analysis = {}
        current_key = None
        current_value = []

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue

            # Check if this line starts a new key
            found_key = False
            for key in [
                "WHAT_THEY_DO", "TARGET_AUDIENCE", "GROWTH_GAP_1",
                "GROWTH_GAP_2", "MEASURABLE_OPPORTUNITY",
                "WHY_LOSING_CUSTOMERS", "PERSONALIZED_OBSERVATION",
                "RECOMMENDED_SERVICE",
            ]:
                if line.upper().startswith(key):
                    if current_key:
                        analysis[current_key] = " ".join(current_value).strip()
                    current_key = key
                    value_part = line[len(key):].lstrip(":").strip()
                    current_value = [value_part] if value_part else []
                    found_key = True
                    break

            if not found_key and current_key:
                current_value.append(line)

        if current_key:
            analysis[current_key] = " ".join(current_value).strip()

        console.print(
            f"[green]OK[/green] Analyzed {prospect.get('Company Name', 'company')}"
        )
        return analysis

    except Exception as e:
        console.print(f"[red]X OpenAI analysis failed: {e}[/red]")
        return {
            "WHAT_THEY_DO": f"A company in the {prospect.get('Industry', 'business')} space",
            "TARGET_AUDIENCE": "Businesses and individuals",
            "GROWTH_GAP_1": "Limited online visibility and digital presence",
            "GROWTH_GAP_2": "No clear lead generation strategy",
            "MEASURABLE_OPPORTUNITY": "Increase qualified leads by 30-50%",
            "WHY_LOSING_CUSTOMERS": "Competitors with stronger digital presence are capturing their market share",
            "PERSONALIZED_OBSERVATION": f"Noticed {prospect.get('Company Name', 'your company')} has room to strengthen its digital footprint",
            "RECOMMENDED_SERVICE": "Lead Generation",
            "error": str(e),
        }
