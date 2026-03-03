#!/usr/bin/env python3
"""
Phase 3b: Refine qualified companies to top 150 candidates.
- Remove false positives (suppliers, retail, small specialty)
- Score and rank by likelihood of being $20M-$500M GC
- Output: top_candidates.json (150 companies)
"""
import json
import re

with open("qualified_companies.json") as f:
    companies = json.load(f)

print(f"Input: {len(companies)} qualified companies")

# Additional exclusions that slipped through
EXCLUDE_TITLE_WORDS = [
    "flooring", "tile", "garage door", "carpet", "cabinet", "window",
    "fence", "fencing", "gutter", "siding", "insulation", "solar",
    "pool", "hot tub", "tree", "moving", "storage", "paint store",
    "hardware store", "home improvement store", "tile store",
    "flooring store", "countertop", "granite", "marble",
    "locksmith", "glass", "mirror", "closet", "blinds", "shutter",
    "irrigation", "sprinkler", "fireplace", "chimney",
]

EXCLUDE_CATEGORY_EXACT = {
    "flooring store", "tile store", "garage door supplier",
    "carpet store", "cabinet store", "window installation service",
    "fence contractor", "gutter cleaning service", "siding contractor",
    "solar energy company", "swimming pool contractor", "tree service",
    "moving company", "storage facility", "paint store",
    "hardware store", "home improvement store", "countertop store",
    "glass & mirror shop", "closet designer",
}

# Scoring: higher = more likely to be target company
def score_company(c):
    score = 0
    cat = (c.get("industry_label") or "").lower()
    cats = [x.lower() for x in (c.get("categories") or [])]
    name = (c.get("company_name") or "").lower()
    all_text = f"{cat} {' '.join(cats)} {name}"

    # Strong positive signals
    if "general contractor" in all_text:
        score += 30
    if "commercial" in all_text:
        score += 20
    if "construction company" in all_text:
        score += 15
    if "design" in all_text and "build" in all_text:
        score += 20
    if "civil" in all_text:
        score += 15
    if "heavy" in all_text:
        score += 10
    if "infrastructure" in all_text:
        score += 10

    # Company name signals for established firms
    if any(w in name for w in ["group", "inc", "corp", "llc", "co.", "& sons",
                                "associates", "partners", "enterprises"]):
        score += 5

    # Review count as size proxy
    reviews = c.get("reviews_count", 0)
    if reviews >= 50:
        score += 15
    elif reviews >= 20:
        score += 10
    elif reviews >= 10:
        score += 5

    # Has LinkedIn = more established
    if c.get("linkedin_company_url"):
        score += 10

    # Negative signals for small/residential
    if "roofing" in all_text and "commercial" not in all_text:
        score -= 5
    if "residential" in all_text and "commercial" not in all_text:
        score -= 10
    if "remodel" in all_text and "commercial" not in all_text:
        score -= 5
    if "handyman" in all_text:
        score -= 20
    if "repair" in all_text and "construction" not in all_text:
        score -= 5

    return score


# Filter and score
refined = []
excluded_count = 0

for c in companies:
    cat = (c.get("industry_label") or "").lower()
    cats = [x.lower() for x in (c.get("categories") or [])]
    name = (c.get("company_name") or "").lower()
    all_text = f"{cat} {' '.join(cats)} {name}"

    # Hard exclusions
    if cat in EXCLUDE_CATEGORY_EXACT or any(ec in cat for ec in EXCLUDE_CATEGORY_EXACT):
        excluded_count += 1
        continue

    if any(kw in all_text for kw in EXCLUDE_TITLE_WORDS):
        excluded_count += 1
        continue

    score = score_company(c)
    c["qualification_score"] = score
    refined.append(c)

# Sort by score descending
refined.sort(key=lambda x: x["qualification_score"], reverse=True)

# Take top 150
top = refined[:150]

print(f"After refinement: {len(refined)} (excluded {excluded_count})")
print(f"Selected top: {len(top)}")

print(f"\nScore distribution (top 150):")
brackets = {"50+": 0, "30-49": 0, "20-29": 0, "10-19": 0, "<10": 0}
for c in top:
    s = c["qualification_score"]
    if s >= 50: brackets["50+"] += 1
    elif s >= 30: brackets["30-49"] += 1
    elif s >= 20: brackets["20-29"] += 1
    elif s >= 10: brackets["10-19"] += 1
    else: brackets["<10"] += 1
for b, cnt in brackets.items():
    print(f"  {b}: {cnt}")

print(f"\nTop 20 candidates:")
for i, c in enumerate(top[:20]):
    print(f"  {i+1}. [{c['qualification_score']}] {c['company_name']} "
          f"({c['headquarters_state']}) - {c['industry_label']} "
          f"- {c['reviews_count']} reviews")

print(f"\nCategory distribution (top 150):")
cats = {}
for c in top:
    cl = c.get("industry_label") or "Unknown"
    cats[cl] = cats.get(cl, 0) + 1
for cat, cnt in sorted(cats.items(), key=lambda x: -x[1])[:15]:
    print(f"  {cat}: {cnt}")

# Build URL list for website crawling
urls_to_crawl = []
for c in top:
    ws = c.get("website")
    if ws:
        urls_to_crawl.append(ws)

print(f"\nWebsites to crawl: {len(urls_to_crawl)}")

with open("top_candidates.json", "w") as f:
    json.dump(top, f, indent=2, ensure_ascii=False)
print(f"Saved to top_candidates.json")

with open("crawl_urls.json", "w") as f:
    json.dump(urls_to_crawl, f, indent=2)
print(f"Saved {len(urls_to_crawl)} URLs to crawl_urls.json")
