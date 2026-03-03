#!/usr/bin/env python3
"""
Construction Company Lead Collection Script
Combines data from:
  1. Google Maps scraper (company info, addresses, phones, emails, social)
  2. B2B Lead Scraper (individual contacts: names, work emails, phones, titles, LinkedIn)
Targets: US construction companies, $10M-$500M revenue
"""

import json
import csv
import urllib.request
import urllib.error
import time
from datetime import datetime

import os
API_TOKEN = os.environ.get("APIFY_API_TOKEN", "")
BASE_URL = "https://api.apify.com/v2"

# Google Maps scraper run IDs
GMAPS_RUN_IDS = [
    "q6deUm13KXIhoXESw",  # Run 1: General construction companies
    "lp82BJxYZiean25eL",  # Run 2: Commercial/industrial construction
    "29tbHPorCB5GxVxOP",  # Run 3: Specialized construction categories
    "HMFb6NFcQucFcqlPF",  # Run 4: Top construction by state
]

# B2B Lead Scraper (individual contacts)
B2B_DATASET_ID = "ISmVA97cEpf9VcYr5"  # x_guru lead scraper dataset

CONSTRUCTION_KEYWORDS = [
    "construct", "contractor", "building", "builder", "excavat",
    "demolit", "paving", "concrete", "steel", "roofing",
    "plumbing", "electrical contractor", "hvac", "mechanical contractor",
    "civil engineer", "architect", "general contractor", "subcontractor",
    "infrastructure", "renovation", "remodel", "restoration",
    "foundation", "framing", "drywall", "mason", "welding",
    "heavy equipment", "grading", "site work", "land development",
    "commercial construction", "residential construction", "industrial construction",
    "highway", "bridge", "tunnel", "pipeline", "utility",
    "design build", "design-build", "construction management",
    "turner", "bechtel", "fluor", "skanska", "aecom",
    "hensel phelps", "whiting-turner", "gilbane", "mortenson",
    "kiewit", "clark", "holder", "mccarthy", "brasfield",
    "suffolk", "balfour beatty", "pcl", "walsh group", "granite",
]


def fetch_dataset_items(dataset_id, max_items=50000):
    """Fetch all items from a dataset with pagination."""
    items = []
    offset = 0
    batch_size = 1000

    while offset < max_items:
        url = f"{BASE_URL}/datasets/{dataset_id}/items?token={API_TOKEN}&limit={batch_size}&offset={offset}"
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode())
                if not data:
                    break
                items.extend(data)
                if len(data) < batch_size:
                    break
                offset += batch_size
        except Exception as e:
            print(f"    Error at offset {offset}: {e}")
            break

    return items


def get_run_dataset_id(run_id):
    """Get the dataset ID for a run."""
    url = f"{BASE_URL}/actor-runs/{run_id}?token={API_TOKEN}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
            return data["data"]["defaultDatasetId"]
    except Exception:
        return None


def is_construction(text):
    """Check if text matches construction keywords."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in CONSTRUCTION_KEYWORDS)


def process_gmaps_data():
    """Process Google Maps scraper data into company records."""
    print("\n--- GOOGLE MAPS DATA ---")
    companies = {}

    for run_id in GMAPS_RUN_IDS:
        dataset_id = get_run_dataset_id(run_id)
        if not dataset_id:
            print(f"  Skipping run {run_id[:10]} - no dataset")
            continue

        print(f"  Fetching run {run_id[:10]}... ", end="", flush=True)
        items = fetch_dataset_items(dataset_id)
        print(f"{len(items)} items")

        for item in items:
            # Build text blob for construction check
            check_text = " ".join(filter(None, [
                item.get("title"),
                item.get("categoryName"),
                str(item.get("categories", "")),
                item.get("description"),
            ]))

            if not is_construction(check_text):
                continue

            # Deduplicate by name+city
            name = (item.get("title") or "").strip()
            city = (item.get("city") or "").strip()
            key = f"{name.lower()}|{city.lower()}"
            if key in companies:
                continue

            # Extract emails
            emails = set()
            for e in (item.get("emails") or []):
                if isinstance(e, str) and "@" in e:
                    emails.add(e)
                elif isinstance(e, dict):
                    addr = e.get("address") or e.get("value") or e.get("email") or ""
                    if "@" in addr:
                        emails.add(addr)

            # Extract social links
            linkedin = ""
            facebook = ""
            instagram = ""
            for ln in (item.get("linkedIns") or []):
                if ln:
                    linkedin = ln if isinstance(ln, str) else str(ln)
                    break
            for fb in (item.get("facebooks") or []):
                if fb:
                    facebook = fb if isinstance(fb, str) else str(fb)
                    break
            for ig in (item.get("instagrams") or []):
                if ig:
                    instagram = ig if isinstance(ig, str) else str(ig)
                    break

            # Extra phones
            extra_phones = []
            for p in (item.get("phones") or []):
                if p:
                    extra_phones.append(str(p))
            for p in (item.get("phonesUncertain") or []):
                if p:
                    extra_phones.append(str(p))

            company = {
                "company_name": name,
                "category": item.get("categoryName") or "",
                "address": item.get("address") or "",
                "street": item.get("street") or "",
                "city": city,
                "state": item.get("state") or "",
                "zip": item.get("postalCode") or "",
                "country": item.get("countryCode") or "US",
                "phone": item.get("phone") or "",
                "phone_unformatted": item.get("phoneUnformatted") or "",
                "additional_phones": "; ".join(extra_phones[:3]),
                "website": item.get("website") or "",
                "email": "; ".join(emails),
                "rating": item.get("totalScore") or "",
                "reviews_count": item.get("reviewsCount") or "",
                "linkedin": linkedin,
                "facebook": facebook,
                "instagram": instagram,
                "google_maps_url": item.get("url") or "",
                "latitude": (item.get("location") or {}).get("lat", ""),
                "longitude": (item.get("location") or {}).get("lng", ""),
            }

            companies[key] = company

    print(f"  Total unique construction companies from Google Maps: {len(companies)}")
    return companies


def process_b2b_data():
    """Process B2B lead scraper data into individual contact records."""
    print("\n--- B2B CONTACT DATA ---")
    print(f"  Fetching dataset {B2B_DATASET_ID}... ", end="", flush=True)
    items = fetch_dataset_items(B2B_DATASET_ID, max_items=50000)
    print(f"{len(items)} items")

    contacts = []
    seen = set()

    for item in items:
        # Check if construction-related
        industry = item.get("industry") or item.get("job_company_industry") or ""
        company = item.get("job_company_name") or ""
        title = item.get("job_title") or ""
        check_text = f"{industry} {company} {title}"

        if not is_construction(check_text):
            continue

        # Check if US-based
        country = (item.get("location_country") or
                   item.get("job_company_location_country") or "")
        if country and "united states" not in country.lower():
            continue

        # Dedup by name + company
        full_name = (item.get("full_name") or "").strip()
        comp_name = (item.get("job_company_name") or "").strip()
        dedup = f"{full_name.lower()}|{comp_name.lower()}"
        if dedup in seen:
            continue
        seen.add(dedup)

        # Extract emails
        work_email = item.get("work_email") or ""
        personal_emails = []
        all_emails = item.get("emails") or []
        for e in all_emails:
            if isinstance(e, dict):
                addr = e.get("address", "")
                etype = e.get("type", "")
                if etype == "personal":
                    personal_emails.append(addr)
                elif not work_email and addr:
                    work_email = addr
            elif isinstance(e, str) and "@" in e:
                if not work_email:
                    work_email = e

        # Extract phones
        mobile = item.get("mobile_phone") or ""
        phone_numbers = []
        for p in (item.get("phone_numbers") or []):
            if isinstance(p, str):
                phone_numbers.append(p)
            elif isinstance(p, dict):
                phone_numbers.append(p.get("number", str(p)))

        # Company size estimation for revenue filtering
        company_size = item.get("job_company_size") or ""

        contact = {
            "full_name": full_name,
            "first_name": (item.get("first_name") or "").strip(),
            "last_name": (item.get("last_name") or "").strip(),
            "job_title": (item.get("job_title") or "").strip(),
            "seniority": "; ".join(item.get("job_title_levels") or []),
            "company_name": comp_name,
            "company_industry": industry.strip(),
            "company_size": company_size,
            "company_website": item.get("job_company_website") or "",
            "company_linkedin": item.get("job_company_linkedin_url") or "",
            "work_email": work_email,
            "personal_email": "; ".join(personal_emails),
            "mobile_phone": mobile,
            "phone_numbers": "; ".join(phone_numbers),
            "linkedin_url": item.get("linkedin_url") or "",
            "location": item.get("location_name") or "",
            "city": item.get("location_locality") or "",
            "state": item.get("location_region") or "",
            "skills": "; ".join((item.get("skills") or [])[:10]),
            "experience_years": item.get("inferred_years_experience") or "",
            "salary_estimate": item.get("inferred_salary") or "",
        }

        contacts.append(contact)

    print(f"  Total US construction contacts: {len(contacts)}")
    return contacts


def main():
    print("=" * 70)
    print("  CONSTRUCTION COMPANY LEAD GENERATION REPORT")
    print(f"  Target: US Construction Companies, $10M-$500M Revenue")
    print(f"  Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # ---- SOURCE 1: Google Maps Company Data ----
    companies = process_gmaps_data()

    # ---- SOURCE 2: B2B Individual Contacts ----
    contacts = process_b2b_data()

    # ---- EXPORT: Company Data (Google Maps) ----
    if companies:
        company_fields = [
            "company_name", "category", "address", "street", "city", "state", "zip",
            "country", "phone", "phone_unformatted", "additional_phones", "website",
            "email", "rating", "reviews_count", "linkedin", "facebook", "instagram",
            "google_maps_url", "latitude", "longitude",
        ]

        with open("construction_companies.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=company_fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(companies.values())
        print(f"\n  Exported {len(companies)} companies -> construction_companies.csv")

        with open("construction_companies.json", "w", encoding="utf-8") as f:
            json.dump(list(companies.values()), f, indent=2, ensure_ascii=False)
        print(f"  Exported {len(companies)} companies -> construction_companies.json")

    # ---- EXPORT: Individual Contact Data (B2B) ----
    if contacts:
        contact_fields = [
            "full_name", "first_name", "last_name", "job_title", "seniority",
            "company_name", "company_industry", "company_size", "company_website",
            "company_linkedin", "work_email", "personal_email", "mobile_phone",
            "phone_numbers", "linkedin_url", "location", "city", "state",
            "skills", "experience_years", "salary_estimate",
        ]

        with open("construction_contacts.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=contact_fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(contacts)
        print(f"  Exported {len(contacts)} contacts -> construction_contacts.csv")

        with open("construction_contacts.json", "w", encoding="utf-8") as f:
            json.dump(contacts, f, indent=2, ensure_ascii=False)
        print(f"  Exported {len(contacts)} contacts -> construction_contacts.json")

    # ---- COMBINED EXPORT ----
    # Merge contacts with company data where company names match
    combined = []
    company_lookup = {}
    for comp in companies.values():
        cname = comp["company_name"].lower().strip()
        company_lookup[cname] = comp

    for contact in contacts:
        row = {}
        cname = contact["company_name"].lower().strip()
        # Try to match with Google Maps company data
        matched_company = company_lookup.get(cname)
        if matched_company:
            row["company_address"] = matched_company.get("address", "")
            row["company_phone"] = matched_company.get("phone", "")
            row["company_email"] = matched_company.get("email", "")
            row["company_rating"] = matched_company.get("rating", "")
            row["company_reviews"] = matched_company.get("reviews_count", "")
            row["google_maps_url"] = matched_company.get("google_maps_url", "")
        else:
            row["company_address"] = ""
            row["company_phone"] = ""
            row["company_email"] = ""
            row["company_rating"] = ""
            row["company_reviews"] = ""
            row["google_maps_url"] = ""

        row.update(contact)
        combined.append(row)

    if combined:
        combined_fields = [
            "full_name", "first_name", "last_name", "job_title", "seniority",
            "company_name", "company_industry", "company_size", "company_website",
            "company_linkedin", "company_address", "company_phone", "company_email",
            "company_rating", "company_reviews", "google_maps_url",
            "work_email", "personal_email", "mobile_phone", "phone_numbers",
            "linkedin_url", "location", "city", "state",
            "skills", "experience_years", "salary_estimate",
        ]

        with open("construction_leads_combined.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=combined_fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(combined)
        print(f"  Exported {len(combined)} combined leads -> construction_leads_combined.csv")

    # ---- SUMMARY ----
    print(f"\n{'=' * 70}")
    print("  SUMMARY REPORT")
    print(f"{'=' * 70}")
    print(f"\n  DATA SOURCES:")
    print(f"    Google Maps Companies: {len(companies)}")
    print(f"    B2B Individual Contacts: {len(contacts)}")

    if companies:
        comp_list = list(companies.values())
        with_email = sum(1 for c in comp_list if c.get("email"))
        with_phone = sum(1 for c in comp_list if c.get("phone"))
        with_website = sum(1 for c in comp_list if c.get("website"))
        with_linkedin = sum(1 for c in comp_list if c.get("linkedin"))

        print(f"\n  COMPANY DATA COVERAGE:")
        print(f"    With email:    {with_email}/{len(comp_list)} ({100*with_email//len(comp_list)}%)")
        print(f"    With phone:    {with_phone}/{len(comp_list)} ({100*with_phone//len(comp_list)}%)")
        print(f"    With website:  {with_website}/{len(comp_list)} ({100*with_website//len(comp_list)}%)")
        print(f"    With LinkedIn: {with_linkedin}/{len(comp_list)} ({100*with_linkedin//len(comp_list)}%)")

        states = {}
        for c in comp_list:
            s = c.get("state") or "Unknown"
            states[s] = states.get(s, 0) + 1
        print(f"\n  TOP STATES (Companies):")
        for s, cnt in sorted(states.items(), key=lambda x: -x[1])[:15]:
            print(f"    {s}: {cnt}")

    if contacts:
        c_with_work_email = sum(1 for c in contacts if c.get("work_email"))
        c_with_personal_email = sum(1 for c in contacts if c.get("personal_email"))
        c_with_phone = sum(1 for c in contacts if c.get("mobile_phone") or c.get("phone_numbers"))
        c_with_linkedin = sum(1 for c in contacts if c.get("linkedin_url"))

        print(f"\n  CONTACT DATA COVERAGE:")
        print(f"    With work email:     {c_with_work_email}/{len(contacts)} ({100*c_with_work_email//max(len(contacts),1)}%)")
        print(f"    With personal email: {c_with_personal_email}/{len(contacts)} ({100*c_with_personal_email//max(len(contacts),1)}%)")
        print(f"    With phone:          {c_with_phone}/{len(contacts)} ({100*c_with_phone//max(len(contacts),1)}%)")
        print(f"    With LinkedIn:       {c_with_linkedin}/{len(contacts)} ({100*c_with_linkedin//max(len(contacts),1)}%)")

        # Top titles
        titles = {}
        for c in contacts:
            t = c.get("job_title") or "Unknown"
            titles[t] = titles.get(t, 0) + 1
        print(f"\n  TOP JOB TITLES:")
        for t, cnt in sorted(titles.items(), key=lambda x: -x[1])[:15]:
            print(f"    {t}: {cnt}")

        # Top companies
        comps = {}
        for c in contacts:
            co = c.get("company_name") or "Unknown"
            comps[co] = comps.get(co, 0) + 1
        print(f"\n  TOP COMPANIES (by # contacts):")
        for co, cnt in sorted(comps.items(), key=lambda x: -x[1])[:20]:
            print(f"    {co}: {cnt}")

    # Sample data
    print(f"\n{'=' * 70}")
    print("  SAMPLE COMPANIES (first 5)")
    print(f"{'=' * 70}")
    for i, comp in enumerate(list(companies.values())[:5]):
        print(f"\n  [{i+1}] {comp['company_name']}")
        print(f"      Category: {comp['category']}")
        print(f"      Address:  {comp['address']}")
        print(f"      Phone:    {comp['phone']}")
        print(f"      Email:    {comp['email']}")
        print(f"      Website:  {comp['website']}")
        print(f"      LinkedIn: {comp['linkedin']}")

    if contacts:
        print(f"\n{'=' * 70}")
        print("  SAMPLE CONTACTS (first 10)")
        print(f"{'=' * 70}")
        for i, ct in enumerate(contacts[:10]):
            print(f"\n  [{i+1}] {ct['full_name']}")
            print(f"      Title:     {ct['job_title']}")
            print(f"      Company:   {ct['company_name']} ({ct['company_size']})")
            print(f"      Work Email: {ct['work_email']}")
            print(f"      Personal:  {ct['personal_email']}")
            print(f"      Phone:     {ct['mobile_phone'] or ct['phone_numbers']}")
            print(f"      LinkedIn:  {ct['linkedin_url']}")
            print(f"      Location:  {ct['location']}")

    print(f"\n{'=' * 70}")
    print("  FILES GENERATED:")
    print(f"    construction_companies.csv  - {len(companies)} companies with addresses, phones, emails")
    print(f"    construction_companies.json - Same data in JSON format")
    print(f"    construction_contacts.csv   - {len(contacts)} individual contacts with names, emails, phones")
    print(f"    construction_contacts.json  - Same data in JSON format")
    print(f"    construction_leads_combined.csv - {len(combined)} merged company + contact data")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
