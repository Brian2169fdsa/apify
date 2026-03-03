#!/usr/bin/env python3
"""
Phase 2: Google Maps Discovery for Construction Companies
Runs discovery across 12 US metros for GC/commercial construction companies.
Budget target: ~$3-4 for discovery.
"""
import json
import urllib.request
import urllib.error
import os
import time
import sys

TOKEN = os.environ.get("APIFY_TOKEN", "")
BASE = "https://api.apify.com/v2"

# 12 construction hub metros
METROS = [
    "New York, NY", "Los Angeles, CA", "Dallas, TX", "Houston, TX",
    "Atlanta, GA", "Chicago, IL", "Seattle, WA", "Phoenix, AZ",
    "Denver, CO", "Washington, DC", "Miami, FL", "San Francisco, CA",
]

# Split into 3 batches of 4 metros each for parallel runs
BATCHES = [METROS[i:i+4] for i in range(0, len(METROS), 4)]

SEARCH_TERMS = [
    "general contractor",
    "commercial construction company",
]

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

def launch_batch(batch_metros, batch_num):
    """Launch a Google Maps scraper run for a batch of metros."""
    searches = []
    for metro in batch_metros:
        for term in SEARCH_TERMS:
            searches.append(f"{term} in {metro}")

    input_config = {
        "searchStringsArray": searches,
        "maxCrawledPlacesPerSearch": 30,
        "language": "en",
        "scrapeContacts": True,  # Extract emails from websites
        "maxImages": 0,
        "maxReviews": 0,
        "onlyDataFromSearchPage": False,
        "skipClosedPlaces": True,
    }

    print(f"  Batch {batch_num}: {len(searches)} searches across {batch_metros}")
    print(f"    Input: {json.dumps(input_config, indent=2)[:200]}...")

    result = api_post("acts/compass~crawler-google-places/runs", input_config)
    run = result["data"]
    print(f"    Run ID: {run['id']}, Dataset: {run['defaultDatasetId']}")
    return {
        "run_id": run["id"],
        "dataset_id": run["defaultDatasetId"],
        "metros": batch_metros,
        "batch_num": batch_num,
    }

def check_run(run_id):
    data = api_get(f"actor-runs/{run_id}")["data"]
    events = data.get("chargedEventCounts", {})
    return {
        "status": data["status"],
        "places": events.get("place-scraped", 0),
        "contacts": events.get("contact-details-scraped", 0),
        "cost": data.get("usageTotalUsd", 0),
    }

def wait_for_runs(runs, max_wait=900):
    """Wait for all runs to finish."""
    start = time.time()
    while time.time() - start < max_wait:
        all_done = True
        total_cost = 0
        for r in runs:
            status = check_run(r["run_id"])
            total_cost += status["cost"]
            print(f"  Batch {r['batch_num']}: {status['status']} | "
                  f"places={status['places']} contacts={status['contacts']} "
                  f"cost=${status['cost']:.2f}")
            if status["status"] in ("RUNNING", "READY"):
                all_done = False

        print(f"  >> Total discovery cost so far: ${total_cost:.2f}")
        if total_cost > 10:
            print("  !! COST WARNING: Discovery exceeding $10, consider stopping")
        if all_done:
            return True
        print(f"  Waiting 30s... ({int(time.time()-start)}s elapsed)\n")
        time.sleep(30)
    return False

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

def main():
    print("=" * 60)
    print("PHASE 2: GOOGLE MAPS DISCOVERY")
    print(f"Metros: {len(METROS)} | Searches/metro: {len(SEARCH_TERMS)}")
    print(f"Max results/search: 30 | Est. max places: {len(METROS)*len(SEARCH_TERMS)*30}")
    print("=" * 60)

    # Launch all 3 batches
    runs = []
    for i, batch in enumerate(BATCHES):
        r = launch_batch(batch, i+1)
        runs.append(r)

    print(f"\nLaunched {len(runs)} runs. Waiting for completion...\n")

    # Wait
    wait_for_runs(runs, max_wait=900)

    # Collect results
    all_places = []
    for r in runs:
        print(f"\nFetching batch {r['batch_num']} dataset {r['dataset_id']}...")
        items = fetch_dataset(r["dataset_id"])
        print(f"  Got {len(items)} raw places")
        all_places.extend(items)

    # Save raw discovery data
    with open("discovery_raw.json", "w") as f:
        json.dump(all_places, f, indent=2, ensure_ascii=False)
    print(f"\nTotal raw places: {len(all_places)}")
    print(f"Saved to discovery_raw.json")

    # Print final cost
    total_cost = 0
    for r in runs:
        status = check_run(r["run_id"])
        total_cost += status["cost"]
    print(f"\nDiscovery total cost: ${total_cost:.2f}")

    # Save run metadata
    meta = {
        "runs": [{
            "run_id": r["run_id"],
            "dataset_id": r["dataset_id"],
            "metros": r["metros"],
        } for r in runs],
        "total_raw_places": len(all_places),
        "total_cost": total_cost,
    }
    with open("discovery_meta.json", "w") as f:
        json.dump(meta, f, indent=2)

if __name__ == "__main__":
    main()
