#!/usr/bin/env python3
"""
Phase 5: Extract executive contacts from crawled website pages.
Parses page text/markdown for:
- Leadership names + titles
- Email addresses
- Phone numbers
- Social media links (LinkedIn, Facebook)
"""
import json
import re
from urllib.parse import urlparse

# Load data
with open("crawl_raw.json") as f:
    pages = json.load(f)
with open("top_candidates.json") as f:
    candidates = json.load(f)

print(f"Pages to parse: {len(pages)}")
print(f"Companies: {len(candidates)}")

# Build domain -> company mapping
domain_to_company = {}
for c in candidates:
    d = c.get("domain", "")
    if d:
        domain_to_company[d] = c

# Executive title patterns
EXEC_TITLES = [
    r"\b(?:chief\s+executive\s+officer)\b",
    r"\bCEO\b",
    r"\b(?:chief\s+operating\s+officer)\b",
    r"\bCOO\b",
    r"\b(?:chief\s+financial\s+officer)\b",
    r"\bCFO\b",
    r"\b(?:chief\s+technology\s+officer)\b",
    r"\bCTO\b",
    r"\bpresident\b(?!\s+(?:of the|trump|biden|obama))",
    r"\bowner\b",
    r"\b(?:co-?)?founder\b",
    r"\bmanaging\s+(?:partner|director|member|principal)\b",
    r"\b(?:executive|senior|sr\.?)\s+vice\s+president\b",
    r"\bvice\s+president\b",
    r"\bVP\b(?!\s+(?:of\s+(?:the|sales|marketing)\b))?",
    r"\bdirector\s+of\s+(?:operations|construction|business\s+development|preconstruction|estimating|project\s+management|safety)\b",
    r"\bprincipal(?:\s+(?:in\s+charge|partner))?\b",
    r"\bgeneral\s+manager\b",
    r"\bproject\s+executive\b",
]

EXEC_PATTERN = re.compile(
    r"|".join(EXEC_TITLES),
    re.IGNORECASE
)

# Words that indicate false positive title matches
TITLE_FALSE_POSITIVES = [
    "contractor", "construction", "contracting", "constructed",
    "constructor", "constructors", "subcontractor",
]

SENIORITY_MAP = {
    "ceo": "C-Suite", "chief executive": "C-Suite",
    "coo": "C-Suite", "chief operating": "C-Suite",
    "cfo": "C-Suite", "chief financial": "C-Suite",
    "cto": "C-Suite", "chief technology": "C-Suite",
    "president": "President",
    "owner": "Owner", "founder": "Owner", "co-founder": "Owner",
    "managing partner": "Owner", "managing director": "VP",
    "managing member": "Owner", "managing principal": "Owner",
    "vice president": "VP", "vp": "VP",
    "executive vice president": "VP", "senior vice president": "VP",
    "director": "Director",
    "principal": "Owner",
    "partner": "Owner",
    "general manager": "VP",
    "superintendent": "Director",
    "project executive": "VP",
}

def get_seniority(title):
    t = title.lower()
    for pattern, level in SENIORITY_MAP.items():
        if pattern in t:
            return level
    return "Director"

# Name pattern - captures "First Last" or "First M. Last" before/after a title
NAME_PATTERN = re.compile(
    r'\b([A-Z][a-z]+(?:\s+[A-Z]\.?)?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b'
)

# Email pattern
EMAIL_PATTERN = re.compile(
    r'\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b'
)

# Phone pattern
PHONE_PATTERN = re.compile(
    r'(?:\+1\s?)?(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4})'
)

# LinkedIn URL pattern
LINKEDIN_PATTERN = re.compile(
    r'https?://(?:www\.)?linkedin\.com/(?:in|company)/[a-zA-Z0-9_-]+'
)

# Facebook URL pattern
FACEBOOK_PATTERN = re.compile(
    r'https?://(?:www\.)?facebook\.com/[a-zA-Z0-9._-]+'
)


def extract_domain_from_url(url):
    try:
        parsed = urlparse(url)
        d = parsed.netloc.lower()
        d = re.sub(r"^www\.", "", d)
        return d
    except Exception:
        return ""


def is_leadership_page(url, text):
    """Check if a page likely contains leadership/team info."""
    url_lower = url.lower()
    text_lower = text[:2000].lower()

    url_signals = any(kw in url_lower for kw in [
        "about", "team", "leadership", "staff", "people",
        "executive", "management", "who-we-are", "meet",
    ])

    text_signals = any(kw in text_lower for kw in [
        "our team", "leadership team", "our leadership",
        "meet our", "executive team", "management team",
        "key personnel", "our people", "company leadership",
        "founded by", "led by", "president and",
    ])

    return url_signals or text_signals


def is_likely_person_name(name):
    """Validate that a string looks like a real person name."""
    parts = name.split()
    if len(parts) < 2 or len(parts) > 4:
        return False
    # Each part should be short (first/last names)
    if any(len(p.replace(".", "")) > 15 for p in parts):
        return False
    # Should not contain common non-name words
    bad_words = {
        "construction", "company", "contractor", "contractors", "building",
        "builder", "builders", "design", "general", "commercial",
        "residential", "industrial", "read", "more", "learn", "click",
        "here", "contact", "privacy", "united", "states", "new", "york",
        "los", "angeles", "san", "francisco", "project", "years",
        "experience", "service", "quality", "team", "about", "our",
        "the", "and", "for", "with", "from", "office", "floor", "suite",
        "north", "south", "east", "west", "case", "study", "view",
        "proven", "since", "luxury", "home", "remodeling", "fort",
        "worth", "golden", "storage", "self", "form", "pdf", "http",
        "www", "today", "past", "sector", "heart", "rich", "text",
        "green", "relationship", "driven", "extraordinary", "goal",
        "water", "mitigation", "prequalification", "hear",
        # Job title words that are NOT names
        "chief", "executive", "officer", "president", "vice",
        "director", "manager", "senior", "superintendent", "analyst",
        "coordinator", "specialist", "associate", "assistant",
        "maintenance", "operations", "business", "development",
        "financial", "operating", "technology", "marketing",
        "employee", "owners", "meet", "serving", "delivering",
        "human", "resources", "lead", "engineer", "safety",
        "estimator", "preconstruction", "accounting", "payroll",
        # Place/company words
        "cahill", "austin", "industries", "enterprises", "group",
        "inc", "llc", "corp",
        # US cities that might look like names
        "des", "moines", "dallas", "houston", "atlanta", "chicago",
        "seattle", "phoenix", "denver", "miami", "portland",
        "tampa", "orlando", "jacksonville", "charlotte",
        "sacramento", "memphis", "nashville", "raleigh",
        "san", "diego", "antonio",
    }
    name_lower = name.lower()
    if any(w in name_lower.split() for w in bad_words):
        return False
    # Each word should start with uppercase (except middle initials)
    for p in parts:
        if not p[0].isupper():
            return False
    return True


def extract_contacts_from_page(text, markdown, url):
    """Extract executive contacts from a page's text content."""
    contacts = []
    full_text = f"{text}\n{markdown}"

    # Check for false-positive trigger: does the page just have
    # "contractor/construction" being matched as "cto/ceo"?
    lines = full_text.split("\n")

    for i, line in enumerate(lines):
        line = line.strip()
        if not line or len(line) > 300:
            continue

        # Check if line contains an exec title
        title_match = EXEC_PATTERN.search(line)
        if not title_match:
            continue

        matched_text = title_match.group().strip()
        matched_start = title_match.start()
        matched_end = title_match.end()

        # CRITICAL: Check for false positives - is this "cto" inside "contractor"?
        # Get the surrounding text
        surrounding = line[max(0, matched_start-5):matched_end+10].lower()
        if any(fp in surrounding for fp in TITLE_FALSE_POSITIVES):
            continue

        # Also check the full word at the match position
        before_char = line[matched_start-1] if matched_start > 0 else " "
        after_char = line[matched_end] if matched_end < len(line) else " "
        if before_char.isalpha() or after_char.isalpha():
            # The match is part of a larger word - skip
            continue

        title_text = matched_text.strip()

        # Look for a name in the same line or adjacent lines
        name = None

        # Check current line for name
        names_in_line = NAME_PATTERN.findall(line)
        for n in names_in_line:
            if is_likely_person_name(n):
                name = n.strip()
                break

        # If no name found, check previous/next lines
        if not name:
            for offset in [-1, -2, 1, 2]:
                adj_idx = i + offset
                if 0 <= adj_idx < len(lines):
                    adj_line = lines[adj_idx].strip()
                    if adj_line and 3 < len(adj_line) < 50:
                        adj_names = NAME_PATTERN.findall(adj_line)
                        for n in adj_names:
                            if is_likely_person_name(n):
                                name = n.strip()
                                break
                    if name:
                        break

        if name:
            # Clean up the title - use just the matched title text
            full_title = title_text

            # Try to capture a bit more context (e.g., "Vice President of Operations")
            after_match = line[matched_end:matched_end+40].strip()
            if after_match and after_match[0:3].lower() in ["of ", "- ", ", "]:
                extra = after_match.split("\n")[0].split("|")[0].strip()
                extra = re.sub(r'[*#\[\]]+', '', extra).strip()
                if len(extra) < 50:
                    full_title = f"{title_text} {extra}".strip()
                    full_title = re.sub(r'\s+', ' ', full_title)

            full_title = full_title.strip(" ,.-|")
            if len(full_title) > 60:
                full_title = title_text

            contacts.append({
                "name": name,
                "title": full_title.title(),
                "seniority": get_seniority(full_title),
                "source_url": url,
            })

    return contacts


def extract_emails_from_text(text):
    """Extract valid company emails."""
    emails = EMAIL_PATTERN.findall(text)
    # Filter out common non-person emails
    filtered = []
    for e in emails:
        e_lower = e.lower()
        if any(skip in e_lower for skip in [
            "noreply", "no-reply", "example.com", "sentry",
            "wixpress", "wordpress", "support@", "admin@",
            "webmaster@", "privacy@", "cookie", "tracking",
            ".png", ".jpg", ".gif",
        ]):
            continue
        filtered.append(e)
    return list(set(filtered))


def extract_phones_from_text(text):
    """Extract phone numbers."""
    return list(set(PHONE_PATTERN.findall(text)))


def extract_social_links(text, markdown):
    """Extract LinkedIn and Facebook URLs."""
    full = f"{text}\n{markdown}"
    linkedins = list(set(LINKEDIN_PATTERN.findall(full)))
    facebooks = list(set(FACEBOOK_PATTERN.findall(full)))
    return linkedins, facebooks


def main():
    # Group pages by domain
    domain_pages = {}
    for page in pages:
        url = page.get("url", "")
        domain = extract_domain_from_url(url)
        if domain not in domain_pages:
            domain_pages[domain] = []
        domain_pages[domain].append(page)

    print(f"Unique domains with pages: {len(domain_pages)}")

    # Process each company
    enriched_companies = []

    for c in candidates:
        domain = c.get("domain", "")
        company_pages = domain_pages.get(domain, [])

        all_contacts = []
        all_emails = []
        all_phones = []
        all_linkedins = []
        all_facebooks = []

        for page in company_pages:
            url = page.get("url", "")
            text = page.get("text", "")
            md = page.get("markdown", "")

            # Extract contacts
            contacts = extract_contacts_from_page(text, md, url)
            all_contacts.extend(contacts)

            # Extract emails/phones from relevant pages
            if is_leadership_page(url, text) or "contact" in url.lower():
                all_emails.extend(extract_emails_from_text(f"{text}\n{md}"))
                all_phones.extend(extract_phones_from_text(f"{text}\n{md}"))

            # Always extract social links
            lins, fbs = extract_social_links(text, md)
            all_linkedins.extend(lins)
            all_facebooks.extend(fbs)

        # Deduplicate contacts by name
        seen_names = set()
        unique_contacts = []
        for ct in all_contacts:
            name_key = ct["name"].lower().strip()
            if name_key not in seen_names:
                seen_names.add(name_key)
                unique_contacts.append(ct)

        # Take top 6 contacts (prioritize by seniority)
        seniority_order = {"C-Suite": 0, "Owner": 1, "President": 2, "VP": 3, "Director": 4}
        unique_contacts.sort(key=lambda x: seniority_order.get(x["seniority"], 5))
        top_contacts = unique_contacts[:6]

        # Deduplicate emails/phones
        all_emails = list(set(all_emails))
        all_phones = list(set(all_phones))

        # Update LinkedIn/Facebook if not already set
        linkedin_company = c.get("linkedin_company_url", "")
        facebook_url = c.get("facebook_url", "")
        for ln in all_linkedins:
            if "/company/" in ln and not linkedin_company:
                linkedin_company = ln
                break
        for fb in all_facebooks:
            if not facebook_url:
                facebook_url = fb
                break

        # Separate personal LinkedIn URLs
        personal_linkedins = [ln for ln in all_linkedins if "/in/" in ln]

        # Try to match emails/phones to contacts
        # Simple heuristic: if first name appears in email, assign it
        for ct in top_contacts:
            first_name = ct["name"].split()[0].lower()
            for email in all_emails:
                if first_name in email.lower():
                    ct["email"] = email
                    ct["email_confidence"] = "med - first name match in domain email"
                    break
            # Assign a personal LinkedIn if available
            for pln in personal_linkedins:
                name_parts = ct["name"].lower().split()
                pln_lower = pln.lower()
                if any(part in pln_lower for part in name_parts if len(part) > 2):
                    ct["linkedin_profile_url"] = pln
                    break

        enriched = {
            "company_name": c["company_name"],
            "website": c["website"],
            "domain": c["domain"],
            "headquarters_city": c.get("headquarters_city", ""),
            "headquarters_state": c.get("headquarters_state", ""),
            "headquarters_address": c.get("headquarters_address", ""),
            "phone_main": c.get("phone_main", ""),
            "industry_label": c.get("industry_label", ""),
            "employee_count": "",
            "revenue_estimate": "",
            "revenue_band_estimate": c.get("revenue_band_estimate", ""),
            "revenue_source": c.get("revenue_source", ""),
            "linkedin_company_url": linkedin_company,
            "facebook_url": facebook_url,
            "google_maps_url": c.get("google_maps_url", ""),
            "source_urls": c.get("source_urls", ""),
            "discovered_emails": all_emails,
            "discovered_phones": all_phones[:5],
            "contacts": top_contacts,
            "pages_crawled": len(company_pages),
            "qualification_score": c.get("qualification_score", 0),
        }
        enriched_companies.append(enriched)

    # Summary stats
    with_contacts = sum(1 for c in enriched_companies if c["contacts"])
    total_contacts = sum(len(c["contacts"]) for c in enriched_companies)
    with_emails = sum(1 for c in enriched_companies
                      if c["discovered_emails"] or
                      any(ct.get("email") for ct in c["contacts"]))
    with_linkedin = sum(1 for c in enriched_companies if c["linkedin_company_url"])

    print(f"\n{'='*60}")
    print("ENRICHMENT RESULTS")
    print(f"{'='*60}")
    print(f"  Companies processed: {len(enriched_companies)}")
    print(f"  With exec contacts:  {with_contacts}")
    print(f"  Total exec contacts: {total_contacts}")
    print(f"  With emails:         {with_emails}")
    print(f"  With LinkedIn:       {with_linkedin}")

    # Show sample
    print(f"\nTop 10 companies with most contacts:")
    sorted_by_contacts = sorted(enriched_companies,
                                key=lambda x: len(x["contacts"]), reverse=True)
    for c in sorted_by_contacts[:10]:
        print(f"  {c['company_name']} ({c['headquarters_state']}): "
              f"{len(c['contacts'])} contacts, "
              f"{len(c['discovered_emails'])} emails")
        for ct in c["contacts"][:3]:
            print(f"    - {ct['name']} | {ct['title']} | {ct['seniority']} | "
                  f"{ct.get('email', '')} | {ct.get('linkedin_profile_url', '')}")

    # Save
    with open("enriched_companies.json", "w") as f:
        json.dump(enriched_companies, f, indent=2, ensure_ascii=False)
    print(f"\nSaved {len(enriched_companies)} enriched companies to enriched_companies.json")


if __name__ == "__main__":
    main()
