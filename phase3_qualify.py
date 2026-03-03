#!/usr/bin/env python3
"""
Phase 3: Deduplicate, filter, and qualify construction companies.
- Remove duplicates by domain
- Filter for construction relevance
- Exclude small/residential-only, staffing, suppliers
- Apply revenue proxy via employee bands + reviews/rating signals
- Output: qualified_companies.json
"""
import json
import re
from urllib.parse import urlparse

# --- Load raw discovery data ---
with open("discovery_raw.json") as f:
    raw = json.load(f)

print(f"Raw places loaded: {len(raw)}")

# --- Construction relevance keywords ---
INCLUDE_CATEGORIES = {
    "general contractor", "contractor", "construction company",
    "building contractor", "commercial construction", "construction firm",
    "civil engineering company", "engineering company", "design-build",
    "construction and maintenance office", "road construction company",
    "steel construction company", "concrete contractor",
    "building materials store",  # sometimes GCs are mis-categorized
}

INCLUDE_KEYWORDS = [
    "construct", "contractor", "builder", "general contractor",
    "design build", "design-build", "commercial construct",
    "civil construct", "infrastructure", "heavy civil",
    "CM/GC", "construction manag", "project delivery",
]

# Exclude these types
EXCLUDE_KEYWORDS = [
    "staffing", "temp agency", "personnel", "recruiting",
    "supply", "supplies", "lumber yard", "home depot", "lowe's",
    "handyman", "handy man", "junk removal", "cleaning",
    "lawn care", "landscap", "pest control",
    "real estate", "realtor", "property management",
    "insurance", "attorney", "lawyer", "accounting",
    "rental", "equipment rental",
]

EXCLUDE_CATEGORIES = {
    "staffing agency", "employment agency", "real estate agency",
    "insurance agency", "temp agency", "lawn care service",
    "pest control service", "cleaning service", "janitorial service",
    "landscaping company",
}


def extract_domain(website):
    """Extract clean domain from a URL."""
    if not website:
        return None
    try:
        parsed = urlparse(website if "://" in website else f"http://{website}")
        domain = parsed.netloc.lower().strip()
        domain = re.sub(r"^www\.", "", domain)
        if not domain or "." not in domain:
            return None
        # Skip social media, directories
        skip_domains = {"facebook.com", "instagram.com", "twitter.com",
                        "linkedin.com", "yelp.com", "google.com",
                        "yellowpages.com", "bbb.org", "manta.com"}
        if any(domain.endswith(s) for s in skip_domains):
            return None
        return domain
    except Exception:
        return None


def is_construction_relevant(place):
    """Check if a place is a construction company."""
    cat = (place.get("categoryName") or "").lower()
    cats = [c.lower() for c in (place.get("categories") or [])]
    title = (place.get("title") or "").lower()
    desc = (place.get("description") or "").lower()
    text = f"{cat} {' '.join(cats)} {title} {desc}"

    # Exclude first
    for kw in EXCLUDE_KEYWORDS:
        if kw in text:
            return False
    for ec in EXCLUDE_CATEGORIES:
        if ec in cat or any(ec in c for c in cats):
            return False

    # Include check
    for ic in INCLUDE_CATEGORIES:
        if ic in cat or any(ic in c for c in cats):
            return True
    for kw in INCLUDE_KEYWORDS:
        if kw in text:
            return True

    return False


def estimate_revenue_band(place):
    """
    Estimate revenue band using proxy signals:
    - Reviews count as a proxy for company size/activity
    - Rating + review volume suggests established business
    - Categories mentioning "commercial" suggest larger firms
    """
    reviews = place.get("reviewsCount") or 0
    cat = (place.get("categoryName") or "").lower()
    cats_text = " ".join([c.lower() for c in (place.get("categories") or [])])
    title = (place.get("title") or "").lower()

    # Signals for larger company
    is_commercial = any(kw in f"{cat} {cats_text} {title}" for kw in
                        ["commercial", "industrial", "heavy civil", "design-build",
                         "design build", "infrastructure", "highway"])

    # Very small operations (likely < $5M)
    if reviews < 5 and not is_commercial:
        return "likely_under_20M", "low_review_count"

    # Medium signals ($20M-$500M target)
    if reviews >= 10 or is_commercial:
        return "potential_20M_500M", "moderate_signals"

    # Default: unknown but possible
    if reviews >= 5:
        return "possible_20M_500M", "some_signals"

    return "unknown", "insufficient_data"


def qualify():
    seen_domains = {}
    seen_names = set()
    qualified = []
    rejected_reasons = {"not_construction": 0, "no_website": 0,
                        "duplicate_domain": 0, "duplicate_name": 0,
                        "too_small": 0}

    for place in raw:
        # Construction relevance
        if not is_construction_relevant(place):
            rejected_reasons["not_construction"] += 1
            continue

        # Must have a website
        website = place.get("website")
        domain = extract_domain(website)
        if not domain:
            rejected_reasons["no_website"] += 1
            continue

        # Deduplicate by domain
        if domain in seen_domains:
            rejected_reasons["duplicate_domain"] += 1
            continue

        # Deduplicate by company name (fuzzy)
        name = (place.get("title") or "").strip()
        name_key = re.sub(r"[^a-z0-9]", "", name.lower())
        if name_key in seen_names:
            rejected_reasons["duplicate_name"] += 1
            continue

        # Revenue estimation
        rev_band, rev_source = estimate_revenue_band(place)
        if rev_band == "likely_under_20M":
            rejected_reasons["too_small"] += 1
            continue

        seen_domains[domain] = True
        seen_names.add(name_key)

        # Extract social links from discovery
        linkedin = ""
        facebook = ""
        for ln in (place.get("linkedIns") or []):
            if ln:
                linkedin = ln if isinstance(ln, str) else str(ln)
                break
        for fb in (place.get("facebooks") or []):
            if fb:
                facebook = fb if isinstance(fb, str) else str(fb)
                break

        # Extract emails
        emails = []
        for e in (place.get("emails") or []):
            if isinstance(e, str) and "@" in e:
                emails.append(e)

        company = {
            "company_name": name,
            "website": website,
            "domain": domain,
            "headquarters_address": place.get("address") or "",
            "headquarters_city": place.get("city") or "",
            "headquarters_state": place.get("state") or "",
            "zip": place.get("postalCode") or "",
            "phone_main": place.get("phone") or "",
            "industry_label": place.get("categoryName") or "",
            "categories": place.get("categories") or [],
            "revenue_band_estimate": rev_band,
            "revenue_source": rev_source,
            "reviews_count": place.get("reviewsCount") or 0,
            "rating": place.get("totalScore") or 0,
            "linkedin_company_url": linkedin,
            "facebook_url": facebook,
            "google_maps_url": place.get("url") or "",
            "discovered_emails": emails,
            "source_urls": place.get("url") or "",
        }
        qualified.append(company)

    # Sort by review count descending (proxy for size)
    qualified.sort(key=lambda x: x.get("reviews_count", 0), reverse=True)

    print(f"\n{'='*60}")
    print("QUALIFICATION RESULTS")
    print(f"{'='*60}")
    print(f"  Raw places:        {len(raw)}")
    print(f"  Qualified:         {len(qualified)}")
    print(f"  Rejected reasons:")
    for reason, count in sorted(rejected_reasons.items(), key=lambda x: -x[1]):
        print(f"    {reason}: {count}")

    print(f"\n  Revenue band distribution:")
    bands = {}
    for c in qualified:
        b = c["revenue_band_estimate"]
        bands[b] = bands.get(b, 0) + 1
    for b, cnt in sorted(bands.items(), key=lambda x: -x[1]):
        print(f"    {b}: {cnt}")

    print(f"\n  Top 10 by review count:")
    for c in qualified[:10]:
        print(f"    {c['company_name']} ({c['headquarters_state']}) - "
              f"{c['reviews_count']} reviews - {c['industry_label']}")

    print(f"\n  State distribution:")
    states = {}
    for c in qualified:
        s = c.get("headquarters_state") or "Unknown"
        states[s] = states.get(s, 0) + 1
    for s, cnt in sorted(states.items(), key=lambda x: -x[1]):
        print(f"    {s}: {cnt}")

    # Save
    with open("qualified_companies.json", "w") as f:
        json.dump(qualified, f, indent=2, ensure_ascii=False)
    print(f"\nSaved {len(qualified)} qualified companies to qualified_companies.json")

    return qualified


if __name__ == "__main__":
    qualify()
