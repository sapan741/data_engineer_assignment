import requests
from bs4 import BeautifulSoup
import pandas as pd
from serpapi import GoogleSearch
from urllib.parse import urljoin, urlparse
import time
from dateutil import parser as dateparser

# --- Configuration ---
SERPAPI_KEY = "d14e578618539675a9f4588968e6ff82ba546e5ba818c2463e8afe7fc9bf76ec"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0 Safari/537.36"
}

companies = [
    {"id": 5875, "name": "Solarkal", "url": "https://www.solarkal.com/"},
    {"id": 11917, "name": "H2Scan", "url": "https://h2scan.com/"},
    {"id": 34005, "name": "Eo Charging", "url": "https://www.eocharging.com/"},
    {"id": 65212, "name": "Prewave", "url": "https://www.prewave.com/"},
    {"id": 18533, "name": "Viriciti", "url": "https://www.chargepoint.com/"},
    {"id": 2805, "name": "EasyMile", "url": "https://www.easymile.com/"},
    {"id": 101741, "name": "Everstream", "url": "https://www.everstream.ai/"},
    {"id": 110133, "name": "Altus Power", "url": "https://www.altuspower.com/"},
    {"id": 12605, "name": "Charm Industrial", "url": "https://www.charmindustrial.com/"},
    {"id": 105894, "name": "Isotropic Systems", "url": "https://www.all.space/"},
    {"id": 400, "name": "Caban Systems", "url": "https://www.cabanenergy.com/"},
    {"id": 34204, "name": "BioBTX", "url": "https://biobtx.com/"},
    {"id": 6134, "name": "Hydrogenious LOHC", "url": "https://hydrogenious.net/"},
    {"id": 12008, "name": "Iogen", "url": "https://www.iogen.com/"},
    {"id": 6997, "name": "Infinited Fiber Company", "url": "https://infinitedfiber.com/"},
]

# --- Helpers ---

def safe_get(url, timeout=10):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        return r.text
    except Exception as e:
        print(f"[ERR] safe_get {url}: {e}")
        return None

def get_description(soup):
    # try meta description
    tag = soup.find("meta", {"name": "description"})
    if tag and tag.get("content"):
        return tag["content"].strip()
    tag = soup.find("meta", {"property": "og:description"})
    if tag and tag.get("content"):
        return tag["content"].strip()
    # fallback: first <p> with some length
    for p in soup.find_all("p"):
        text = p.get_text().strip()
        if len(text) > 80:
            return text
    return ""

def find_about_page(soup, base_url):
    for a in soup.find_all("a", href=True):
        href = a["href"].lower()
        txt = (a.get_text() or "").lower()
        if any(k in href for k in ["about", "company", "who-we", "our-story"]) or any(k in txt for k in ["about", "company"]):
            return urljoin(base_url, a["href"])
    return None

def get_offices_and_hq(soup):
    offices = []
    hq = ""
    text = soup.get_text(separator="\n")
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for line in lines:
        low = line.lower()
        if any(k in low for k in ["headquarter", "head office", "hq"]):
            offices.append(line)
            if not hq:
                hq = line
        elif any(k in low for k in ["office", "location", "locations"]):
            if len(line) < 120:
                offices.append(line)
    # dedupe
    offices = list(dict.fromkeys(offices))
    return offices, hq

def get_clients(soup, base_url):
    clients = set()
    for sect in soup.find_all(["section", "div"]):
        txt = (sect.get_text() or "").lower()
        if any(k in txt for k in ["client", "partner", "customer", "trusted by", "our customers"]):
            imgs = sect.find_all("img", src=True)
            for img in imgs:
                alt = (img.get("alt") or "").strip()
                if alt and len(alt) < 100:
                    clients.add(alt)
                else:
                    # fallback: image filename
                    name = urlparse(img["src"]).path.split("/")[-1]
                    clients.add(name)
    return list(clients)

def serpapi_news_search(company_name, num=3):
    """ Use SerpAPI to search latest news for the company """
    params = {
        "engine": "google",
        "q": f"{company_name} news",
        "api_key": SERPAPI_KEY,
        "tbm": "nws",
    }
    try:
        res = GoogleSearch(params).get_dict()
        news = []
        if "news_results" in res:
            for item in res["news_results"][:num]:
                title = item.get("title")
                link = item.get("link")
                snippet = item.get("snippet")
                date = item.get("date")
                news.append({
                    "title": title,
                    "url": link,
                    "summary": snippet,
                    "date": date
                })
        return news
    except Exception as e:
        print(f"[ERR] serpapi search: {company_name} -> {e}")
        return []

def scrape_company(c):
    print("Scraping:", c["name"])
    html = safe_get(c["url"])
    if html is None:
        return None
    soup = BeautifulSoup(html, "html.parser")

    desc = get_description(soup)

    # offices & HQ
    offices, hq = get_offices_and_hq(soup)

    # clients
    clients = get_clients(soup, c["url"])

    # news
    news = serpapi_news_search(c["name"], num=3)

    return {
        "id": c["id"],
        "name": c["name"],
        "website": c["url"],
        "description": desc,
        "hq": hq,
        "offices": offices,
        "clients": clients,
        "news": news
    }

def main():
    all_records = []
    for c in companies:
        rec = scrape_company(c)
        if rec:
            all_records.append(rec)
        time.sleep(1)

    # Prepare rows
    rows = []
    for rec in all_records:
        # if no news records, create one empty
        if not rec["news"]:
            rec["news"] = [{"title": "", "url": "", "summary": "", "date": ""}]

        for news in rec["news"]:
            rows.append({
                "Company ID": rec["id"],
                "Company Name": rec["name"],
                "Website": rec["website"],
                "Description": rec["description"],
                "HQ": rec["hq"],
                "Offices": "; ".join(rec["offices"]),
                "Clients": "; ".join(rec["clients"]),
                "News Title": news.get("title", ""),
                "News Date": news.get("date", ""),
                "News URL": news.get("url", ""),
                "News Summary": news.get("summary", "")
            })

    df = pd.DataFrame(rows)
    # Save Excel + CSV
    df.to_excel("companies_full_output.xlsx", index=False)
    print("Saved companies_full_output.xlsx / .csv")

if __name__ == "__main__":
    main()
