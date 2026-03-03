#!/usr/bin/env python3
"""
Phase 4: Crawl company websites for leadership/executive contacts.
Strategy:
- Crawl targeted pages (/about, /team, /leadership, /contact, /our-team, /staff)
- Extract names, titles, emails, phones, social links
- Budget: ~$5-10 for 150 sites × ~5 pages each
"""
import json
import urllib.request
import urllib.error
import os
import time

TOKEN = os.environ.get("APIFY_TOKEN", "")
BASE = "https://api.apify.com/v2"

# Load candidates
with open("top_candidates.json") as f:
    candidates = json.load(f)

print(f"Candidates to enrich: {len(candidates)}")

# Build start URLs - target likely leadership/contact pages
def build_start_urls(companies):
    urls = []
    suffixes = [
        "", "/about", "/about-us", "/our-team", "/team",
        "/leadership", "/staff", "/contact", "/contact-us",
        "/people", "/executives", "/management",
    ]
    for c in companies:
        ws = c.get("website", "").rstrip("/")
        if not ws:
            continue
        # Add the homepage and key subpages
        for suffix in suffixes:
            urls.append({"url": f"{ws}{suffix}"})
    return urls


def api_post(endpoint, body):
    url = f"{BASE}/{endpoint}?token={TOKEN}"
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())


def api_get(url_path):
    url = f"{BASE}/{url_path}?token={TOKEN}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def check_run(run_id):
    data = api_get(f"actor-runs/{run_id}")["data"]
    return {
        "status": data["status"],
        "cost": data.get("usageTotalUsd", 0),
        "dataset_id": data.get("defaultDatasetId"),
    }


def fetch_dataset(dataset_id):
    items = []
    offset = 0
    while True:
        url = f"{BASE}/datasets/{dataset_id}/items?token={TOKEN}&limit=1000&offset={offset}"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=120) as resp:
            batch = json.loads(resp.read().decode())
        if not batch:
            break
        items.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000
    return items


def launch_crawl(companies, batch_name):
    """Launch website-content-crawler for a batch."""
    start_urls = build_start_urls(companies)
    print(f"  {batch_name}: {len(companies)} companies, {len(start_urls)} URLs")

    # Use website-content-crawler with targeted settings
    input_config = {
        "startUrls": start_urls,
        "crawlerType": "cheerio",  # Fast HTML-only crawler, cheapest
        "maxCrawlDepth": 1,  # Only follow links 1 level deep from start URLs
        "maxCrawlPages": len(companies) * 6,  # ~6 pages per company
        "maxRequestsPerCrawl": len(companies) * 8,
        "includeUrlGlobs": [
            "*/about*", "*/team*", "*/leadership*", "*/staff*",
            "*/contact*", "*/people*", "*/executive*", "*/management*",
            "*/our-team*", "*/who-we-are*", "*/meet*",
        ],
        "excludeUrlGlobs": [
            "*/blog/*", "*/news/*", "*/projects/*", "*/portfolio/*",
            "*/careers/*", "*/jobs/*", "*/privacy*", "*/terms*",
            "*.pdf", "*.jpg", "*.png", "*.gif",
        ],
        "maxScrollHeightPixels": 0,
        "removeCookieWarnings": True,
        "removeElementsCssSelector": "nav, footer, header, script, style, .cookie-notice",
    }

    result = api_post("acts/apify~website-content-crawler/runs", input_config)
    run = result["data"]
    print(f"    Run ID: {run['id']}, Dataset: {run['defaultDatasetId']}")
    return run["id"], run["defaultDatasetId"]


def main():
    print("=" * 60)
    print("PHASE 4: WEBSITE ENRICHMENT")
    print("=" * 60)

    # Split into 3 batches of 50 for parallel processing
    batches = []
    batch_size = 50
    for i in range(0, len(candidates), batch_size):
        batch = candidates[i:i+batch_size]
        batch_num = i // batch_size + 1
        run_id, dataset_id = launch_crawl(batch, f"Batch {batch_num}")
        batches.append({
            "run_id": run_id,
            "dataset_id": dataset_id,
            "companies": batch,
            "batch_num": batch_num,
        })

    print(f"\nLaunched {len(batches)} crawl runs. Waiting...")

    # Wait for all to complete
    start = time.time()
    max_wait = 1200  # 20 min max
    while time.time() - start < max_wait:
        all_done = True
        total_cost = 0
        for b in batches:
            status = check_run(b["run_id"])
            total_cost += status["cost"]
            print(f"  Batch {b['batch_num']}: {status['status']} cost=${status['cost']:.2f}")
            if status["status"] in ("RUNNING", "READY"):
                all_done = False

        print(f"  >> Enrichment cost: ${total_cost:.2f}")
        if total_cost > 30:
            print("  !! COST WARNING: Approaching budget limit!")
        if all_done:
            break
        print(f"  Waiting 30s... ({int(time.time()-start)}s elapsed)\n")
        time.sleep(30)

    # Collect all crawled data
    all_pages = []
    for b in batches:
        print(f"\nFetching batch {b['batch_num']}...")
        pages = fetch_dataset(b["dataset_id"])
        print(f"  Got {len(pages)} pages")
        all_pages.extend(pages)

    print(f"\nTotal crawled pages: {len(all_pages)}")

    # Save raw crawl data
    with open("crawl_raw.json", "w") as f:
        json.dump(all_pages, f, indent=2, ensure_ascii=False)
    print(f"Saved to crawl_raw.json")

    # Final cost
    total_cost = sum(check_run(b["run_id"])["cost"] for b in batches)
    print(f"Enrichment total cost: ${total_cost:.2f}")

    # Save metadata
    with open("crawl_meta.json", "w") as f:
        json.dump({
            "batches": [{
                "run_id": b["run_id"],
                "dataset_id": b["dataset_id"],
                "batch_num": b["batch_num"],
            } for b in batches],
            "total_pages": len(all_pages),
            "total_cost": total_cost,
        }, f, indent=2)


if __name__ == "__main__":
    main()
