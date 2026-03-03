#!/usr/bin/env python3
"""
Phase 6: Assemble final CSV + JSON deliverables.
- Flatten enriched data into the required CSV column format
- One row per company-contact pair (up to 6 contacts per company)
- Companies without contacts get one row with blank contact fields
- Apply final quality filters
"""
import json
import csv
import re
from datetime import datetime

with open("enriched_companies.json") as f:
    companies = json.load(f)

print(f"Enriched companies: {len(companies)}")

# Final false-positive name filter
def is_valid_contact(ct):
    name = (ct.get("name") or "").strip()
    if not name or len(name) < 4:
        return False
    parts = name.split()
    if len(parts) < 2:
        return False
    # Must not look like a school, place, or generic phrase
    bad_patterns = [
        "school", "university", "college", "middle",
        "high school", "elementary", "academy",
        "county", "department", "division",
        "inc", "llc", "corp", "ltd",
        "construction", "contractor", "builders",
        "engineering meets", "where ", "how ", "what ",
        "human resource", "lead engineer",
        "des moines", "san diego", "san antonio",
    ]
    name_lower = name.lower()
    if any(bp in name_lower for bp in bad_patterns):
        return False
    # Each part should look like a name (capitalize, reasonable length)
    for p in parts:
        if len(p) > 18:
            return False
        if not p[0].isupper():
            return False
    return True


def clean_title(title):
    """Clean up title text."""
    if not title:
        return ""
    # Remove markdown artifacts
    title = re.sub(r'[*#\[\]|]+', '', title).strip()
    # Remove leading/trailing commas, dashes
    title = title.strip(" ,.-")
    # Capitalize properly
    title = title.title()
    # Fix common abbreviations
    title = title.replace("Ceo", "CEO").replace("Cfo", "CFO")
    title = title.replace("Coo", "COO").replace("Cto", "CTO")
    title = title.replace("Vp ", "VP ").replace(" Of ", " of ")
    return title


def determine_email_confidence(email, domain, name):
    """Determine confidence level for an email match."""
    if not email:
        return ""
    email_lower = email.lower()
    if domain and domain.lower() in email_lower:
        name_parts = name.lower().split()
        if any(p in email_lower for p in name_parts if len(p) > 2):
            return "high - name match on company domain"
        return "med - company domain email"
    return "low - domain mismatch"


# Build final rows
rows = []
companies_with_contacts = 0
companies_with_emails = 0
companies_with_phones = 0
total_contacts = 0

for c in companies:
    contacts = [ct for ct in c.get("contacts", []) if is_valid_contact(ct)]
    all_emails = c.get("discovered_emails", [])
    all_phones = c.get("discovered_phones", [])
    domain = c.get("domain", "")

    # Build source URLs
    source_parts = [c.get("google_maps_url", "")]
    for ct in contacts:
        if ct.get("source_url"):
            source_parts.append(ct["source_url"])
    source_urls = "|".join(list(dict.fromkeys(filter(None, source_parts))))  # unique, ordered

    base_row = {
        "company_name": c.get("company_name", ""),
        "website": c.get("website", ""),
        "domain": domain,
        "headquarters_city": c.get("headquarters_city", ""),
        "headquarters_state": c.get("headquarters_state", ""),
        "headquarters_address": c.get("headquarters_address", ""),
        "phone_main": c.get("phone_main", ""),
        "industry_label": c.get("industry_label", ""),
        "employee_count": c.get("employee_count", ""),
        "revenue_estimate": c.get("revenue_estimate", ""),
        "revenue_band_estimate": c.get("revenue_band_estimate", ""),
        "revenue_source": c.get("revenue_source", ""),
        "linkedin_company_url": c.get("linkedin_company_url", ""),
        "facebook_url": c.get("facebook_url", ""),
        "google_maps_url": c.get("google_maps_url", ""),
        "source_urls": source_urls,
    }

    if contacts:
        companies_with_contacts += 1
        for ct in contacts[:6]:
            row = base_row.copy()
            name = ct.get("name", "")
            email = ct.get("email", "")

            # Try to assign unmatched emails to contacts
            if not email and all_emails:
                first_name = name.split()[0].lower() if name else ""
                for e in all_emails:
                    if first_name and len(first_name) > 2 and first_name in e.lower():
                        email = e
                        break

            row["contact_full_name"] = name
            row["contact_title"] = clean_title(ct.get("title", ""))
            row["contact_seniority"] = ct.get("seniority", "")
            row["contact_email"] = email
            row["email_confidence"] = determine_email_confidence(email, domain, name)
            row["contact_phone"] = ""  # Only include if directly attributed
            row["linkedin_profile_url"] = ct.get("linkedin_profile_url", "")
            row["contact_source_url"] = ct.get("source_url", "")
            rows.append(row)
            total_contacts += 1

            if email:
                companies_with_emails += 1
    else:
        # Company without contacts - still include
        row = base_row.copy()
        row["contact_full_name"] = ""
        row["contact_title"] = ""
        row["contact_seniority"] = ""
        row["contact_email"] = ""
        row["email_confidence"] = ""
        row["contact_phone"] = ""
        row["linkedin_profile_url"] = ""
        row["contact_source_url"] = ""

        # Assign general company email if available
        if all_emails:
            row["contact_email"] = all_emails[0]
            row["email_confidence"] = "low - general company email, no name"
            companies_with_emails += 1

        rows.append(row)

    if all_phones:
        companies_with_phones += 1

# Write CSV
csv_fields = [
    "company_name", "website", "domain",
    "headquarters_city", "headquarters_state", "headquarters_address",
    "phone_main", "industry_label",
    "employee_count", "revenue_estimate", "revenue_band_estimate", "revenue_source",
    "linkedin_company_url", "facebook_url", "google_maps_url", "source_urls",
    "contact_full_name", "contact_title", "contact_seniority",
    "contact_email", "email_confidence",
    "contact_phone", "linkedin_profile_url", "contact_source_url",
]

with open("final_construction_leads.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=csv_fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)

# Write JSON
with open("final_construction_leads.json", "w", encoding="utf-8") as f:
    json.dump(rows, f, indent=2, ensure_ascii=False)

# Also export a company-level summary JSON
company_summary = []
for c in companies:
    contacts = [ct for ct in c.get("contacts", []) if is_valid_contact(ct)]
    company_summary.append({
        "company_name": c.get("company_name", ""),
        "domain": c.get("domain", ""),
        "headquarters_state": c.get("headquarters_state", ""),
        "phone_main": c.get("phone_main", ""),
        "industry_label": c.get("industry_label", ""),
        "linkedin_company_url": c.get("linkedin_company_url", ""),
        "contacts_count": len(contacts),
        "emails_found": len(c.get("discovered_emails", [])),
    })

with open("company_summary.json", "w", encoding="utf-8") as f:
    json.dump(company_summary, f, indent=2, ensure_ascii=False)

# Summary
unique_companies = len(set(r["domain"] for r in rows if r["domain"]))
named_contacts = sum(1 for r in rows if r["contact_full_name"])
with_email = sum(1 for r in rows if r["contact_email"])
with_linkedin_profile = sum(1 for r in rows if r["linkedin_profile_url"])
with_company_linkedin = sum(1 for r in rows if r["linkedin_company_url"])

print(f"\n{'='*60}")
print("FINAL DELIVERABLE SUMMARY")
print(f"{'='*60}")
print(f"  Total CSV rows:           {len(rows)}")
print(f"  Unique companies:         {unique_companies}")
print(f"  With named exec contacts: {companies_with_contacts}")
print(f"  Total exec contacts:      {named_contacts}")
print(f"  With exec email:          {with_email}")
print(f"  With LinkedIn (profile):  {with_linkedin_profile}")
print(f"  With LinkedIn (company):  {with_company_linkedin}")
print(f"  With main phone:          {companies_with_phones}")

print(f"\n  COST BREAKDOWN:")
print(f"    Discovery (Google Maps): ~$6.05")
print(f"    Website crawl:           ~$0.48")
print(f"    Total Apify spend:       ~$6.53")
print(f"    Budget remaining:        ~$33.47 of $40")

print(f"\n  FILES:")
print(f"    final_construction_leads.csv   ({len(rows)} rows)")
print(f"    final_construction_leads.json  ({len(rows)} records)")
print(f"    company_summary.json           ({len(company_summary)} companies)")

# Show sample high-quality rows
print(f"\n{'='*60}")
print("SAMPLE HIGH-QUALITY LEADS")
print(f"{'='*60}")
samples = [r for r in rows if r["contact_full_name"] and r["contact_seniority"] in ("C-Suite", "Owner", "President")]
for r in samples[:15]:
    print(f"\n  {r['company_name']} ({r['headquarters_state']})")
    print(f"    {r['contact_full_name']} - {r['contact_title']} [{r['contact_seniority']}]")
    print(f"    Email: {r['contact_email'] or '—'} ({r['email_confidence'] or 'none'})")
    print(f"    LinkedIn: {r['linkedin_profile_url'] or '—'}")
    print(f"    Company: {r['website']} | Phone: {r['phone_main']}")

print(f"\n{'='*60}")
print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print(f"{'='*60}")
