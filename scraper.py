#!/usr/bin/env python3
"""
SRMF — SRM Faculty Data Scraper
Scrapes all faculty data from srmist.edu.in/staff-finder/
"""

import cloudscraper
import requests
from bs4 import BeautifulSoup
import json
import csv
import time
import logging
import argparse
import os
import re
import sys
import random
from urllib.parse import urljoin
from pathlib import Path
from datetime import datetime

try:
    from tqdm import tqdm
except ImportError:
    # Fallback if tqdm not installed
    def tqdm(iterable, **kwargs):
        total = kwargs.get("total", None)
        desc = kwargs.get("desc", "")
        for i, item in enumerate(iterable):
            if total:
                print(f"\r{desc}: {i+1}/{total}", end="", flush=True)
            yield item
        print()


# =============================================================================
# Constants
# =============================================================================
BASE_URL = "https://www.srmist.edu.in"
STAFF_FINDER_URL = f"{BASE_URL}/staff-finder/"
AJAX_URL = f"{BASE_URL}/wp-admin/admin-ajax.php"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": STAFF_FINDER_URL,
}

AJAX_HEADERS = {
    **HEADERS,
    "X-Requested-With": "XMLHttpRequest",
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    "Accept": "*/*",
}

# Tab names expected on faculty profile pages
EXPECTED_TABS = [
    "education",
    "publications",
    "awards",
    "workshops",
    "work experience",
    "memberships",
    "responsibilities",
]

# =============================================================================
# Logging Setup
# =============================================================================
def setup_logging(verbose=False):
    """Configure logging with file + console output."""
    log_level = logging.DEBUG if verbose else logging.INFO
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"
    )

    logger = logging.getLogger("srmf")
    logger.setLevel(log_level)

    # Console handler
    ch = logging.StreamHandler()
    ch.setLevel(log_level)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    # File handler
    fh = logging.FileHandler("scraper.log", mode="a")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    )
    logger.addHandler(fh)

    return logger


log = logging.getLogger("srmf")


# =============================================================================
# Session Factory
# =============================================================================
def create_session(proxies_list=None):
    """Create cloudscraper session to bypass AWS WAF/CAPTCHA."""
    session = cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "linux", "desktop": True},
    )
    session.headers.update(HEADERS)
    
    if proxies_list:
        proxy = random.choice(proxies_list)
        session.proxies = {"http": proxy, "https": proxy}
        log.debug(f"Using proxy: {proxy}")
        
    return session


# =============================================================================
# URL Discovery — Multiple Strategies
# =============================================================================
def discover_from_sitemap(session):
    """Try WordPress / AIOSEO sitemaps to find faculty URLs."""
    faculty_urls = set()

    # AIOSEO sitemap patterns
    sitemap_patterns = [
        "/faculties-sitemap.xml",
        "/faculties-sitemap1.xml",
        "/faculties-sitemap2.xml",
        "/faculties-sitemap3.xml",
        "/faculties-sitemap4.xml",
        "/faculties-sitemap5.xml",
        "/faculties-sitemap6.xml",
        "/faculties-sitemap7.xml",
        "/faculties-sitemap8.xml",
        "/faculties-sitemap9.xml",
        "/faculties-sitemap10.xml",
        # WP core sitemaps
        "/wp-sitemap-posts-faculties-1.xml",
        "/wp-sitemap-posts-faculties-2.xml",
        "/wp-sitemap-posts-faculties-3.xml",
        "/wp-sitemap-posts-faculties-4.xml",
        "/wp-sitemap-posts-faculties-5.xml",
    ]

    for pattern in sitemap_patterns:
        url = BASE_URL + pattern
        try:
            resp = session.get(url, timeout=15)
            if resp.status_code == 200 and "<loc>" in resp.text:
                soup = BeautifulSoup(resp.text, "xml")
                locs = soup.find_all("loc")
                count_before = len(faculty_urls)
                for loc in locs:
                    link = loc.text.strip()
                    if "/faculty/" in link:
                        faculty_urls.add(link)
                found = len(faculty_urls) - count_before
                if found > 0:
                    log.info(f"Sitemap {pattern}: found {found} URLs")
            else:
                log.debug(f"Sitemap {pattern}: status {resp.status_code}")
        except Exception as e:
            log.debug(f"Sitemap {pattern} failed: {e}")

    return faculty_urls


def extract_nonce_from_page(session):
    """Fetch staff-finder page and extract AJAX nonce."""
    try:
        resp = session.get(STAFF_FINDER_URL, timeout=20)
        resp.raise_for_status()

        # Look for: var ajax_display = {"ajax_url":"...","nonce":"..."}
        match = re.search(
            r'var\s+ajax_display\s*=\s*\{[^}]*"nonce"\s*:\s*"([^"]+)"', resp.text
        )
        if match:
            return match.group(1), resp.text
        log.debug("Could not extract nonce from staff-finder page")
        return None, resp.text
    except Exception as e:
        log.error(f"Failed to fetch staff-finder page: {e}")
        return None, None


def extract_department_ids(page_html):
    """Extract all department IDs from the staff-finder form."""
    departments = []
    if not page_html:
        return departments

    soup = BeautifulSoup(page_html, "lxml")
    dept_select = soup.find("select", {"name": "department"})
    if dept_select:
        for option in dept_select.find_all("option"):
            val = option.get("value", "").strip()
            if val:
                departments.append(
                    {"id": val, "name": option.text.strip()}
                )
    return departments


def discover_from_ajax(session, nonce, page_html):
    """Try AJAX calls to discover faculty URLs."""
    faculty_urls = set()

    if not nonce:
        log.warning("No nonce available, skipping AJAX discovery")
        return faculty_urls

    # Try various AJAX action names the plugin might use
    action_names = [
        "display_staff",
        "filter_staff",
        "staff_filter",
        "get_staff",
        "load_staff",
        "search_staff",
        "staff_search",
    ]

    for action in action_names:
        try:
            # Try with empty filters (get all)
            data = {
                "action": action,
                "nonce": nonce,
                "page": 1,
                "campus": "",
                "college": "",
                "department": "",
                "faculty": "",
                "facultyType": "",
                "designation": "",
            }
            resp = session.post(
                AJAX_URL, data=data, headers=AJAX_HEADERS, timeout=20
            )
            if resp.status_code == 200 and "/faculty/" in resp.text:
                soup = BeautifulSoup(resp.text, "lxml")
                links = soup.find_all("a", href=re.compile(r"/faculty/"))
                for link in links:
                    href = link.get("href", "")
                    if href:
                        full_url = urljoin(BASE_URL, href)
                        faculty_urls.add(full_url)
                log.info(
                    f"AJAX action '{action}': found {len(links)} links"
                )

                # Try pagination
                page_num = 2
                while True:
                    data["page"] = page_num
                    resp = session.post(
                        AJAX_URL, data=data, headers=AJAX_HEADERS, timeout=20
                    )
                    if resp.status_code != 200 or "/faculty/" not in resp.text:
                        break
                    soup = BeautifulSoup(resp.text, "lxml")
                    links = soup.find_all("a", href=re.compile(r"/faculty/"))
                    if not links:
                        break
                    for link in links:
                        href = link.get("href", "")
                        if href:
                            faculty_urls.add(urljoin(BASE_URL, href))
                    log.debug(f"AJAX page {page_num}: {len(links)} links")
                    page_num += 1
                    time.sleep(0.5)

                if faculty_urls:
                    break  # Found working action, stop trying others
        except Exception as e:
            log.debug(f"AJAX action '{action}' failed: {e}")

    return faculty_urls


def discover_by_department_crawl(session, nonce, page_html):
    """Crawl department-by-department through the filter form."""
    faculty_urls = set()
    departments = extract_department_ids(page_html)

    if not departments:
        log.warning("No departments found in page HTML")
        return faculty_urls

    if not nonce:
        log.warning("No nonce for department crawl")
        return faculty_urls

    log.info(f"Crawling {len(departments)} departments for faculty URLs...")

    action_names = ["display_staff", "filter_staff"]

    for dept in tqdm(departments, desc="Departments"):
        for action in action_names:
            try:
                page_num = 1
                while True:
                    data = {
                        "action": action,
                        "nonce": nonce,
                        "page": page_num,
                        "department": dept["id"],
                        "campus": "",
                        "college": "",
                        "faculty": "",
                        "facultyType": "",
                        "designation": "",
                    }
                    resp = session.post(
                        AJAX_URL, data=data, headers=AJAX_HEADERS, timeout=20
                    )
                    if resp.status_code != 200:
                        break

                    soup = BeautifulSoup(resp.text, "lxml")
                    links = soup.find_all("a", href=re.compile(r"/faculty/"))
                    if not links:
                        break

                    for link in links:
                        href = link.get("href", "")
                        if href:
                            faculty_urls.add(urljoin(BASE_URL, href))

                    page_num += 1
                    time.sleep(0.3)

                if faculty_urls:
                    break  # This action worked
            except Exception:
                continue
        time.sleep(0.2)

    return faculty_urls


def discover_from_html_crawl(session):
    """Fallback: crawl the staff-finder page for any embedded faculty links."""
    faculty_urls = set()
    try:
        resp = session.get(STAFF_FINDER_URL, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        links = soup.find_all("a", href=re.compile(r"/faculty/[^/]+/"))
        for link in links:
            href = link.get("href", "")
            if href:
                faculty_urls.add(urljoin(BASE_URL, href))
        if faculty_urls:
            log.info(f"HTML crawl: found {len(faculty_urls)} URLs on page")
    except Exception as e:
        log.error(f"HTML crawl failed: {e}")
    return faculty_urls


def discover_faculty_urls(session):
    """
    Multi-strategy URL discovery.
    Tries: sitemaps → AJAX → department crawl → HTML crawl
    """
    log.info("=" * 60)
    log.info("PHASE 1: Discovering faculty URLs")
    log.info("=" * 60)

    # Strategy 1: Sitemaps (fastest, most reliable)
    log.info("Trying sitemap discovery...")
    urls = discover_from_sitemap(session)
    if urls:
        log.info(f"Sitemap discovery: {len(urls)} total URLs found")
        return sorted(urls)

    # Strategy 2: AJAX with empty filters
    log.info("Sitemaps empty. Trying AJAX discovery...")
    nonce, page_html = extract_nonce_from_page(session)
    urls = discover_from_ajax(session, nonce, page_html)
    if urls:
        log.info(f"AJAX discovery: {len(urls)} total URLs found")
        return sorted(urls)

    # Strategy 3: Department-by-department crawl
    log.info("AJAX empty. Trying department crawl...")
    urls = discover_by_department_crawl(session, nonce, page_html)
    if urls:
        log.info(f"Department crawl: {len(urls)} total URLs found")
        return sorted(urls)

    # Strategy 4: HTML page crawl (last resort)
    log.info("Department crawl empty. Trying HTML crawl...")
    urls = discover_from_html_crawl(session)
    if urls:
        log.info(f"HTML crawl: {len(urls)} total URLs found")
        return sorted(urls)

    log.error("All discovery strategies failed. No faculty URLs found.")
    return []


# =============================================================================
# Faculty Page Parser
# =============================================================================
def extract_photo_url(soup):
    """Extract faculty photo URL from page."""
    # Method 1: CSS background-image in inline style
    for div in soup.find_all("div", style=True):
        style = div.get("style", "")
        match = re.search(r"background:\s*url\(([^)]+)\)", style)
        if match:
            url = match.group(1).strip("'\" ")
            if url and "wp-content/uploads" in url:
                return url

    # Method 2: Look for background-image CSS property
    for style_tag in soup.find_all("style"):
        text = style_tag.string or ""
        match = re.search(
            r"background:\s*url\(([^)]+)\)\s*center/cover", text
        )
        if match:
            url = match.group(1).strip("'\" ")
            if url and "wp-content/uploads" in url:
                return url

    # Method 3: Schema.org image
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string)
            graph = data.get("@graph", [])
            for item in graph:
                if item.get("@type") == "WebPage":
                    img = item.get("image", {})
                    if isinstance(img, dict):
                        return img.get("url", "")
        except (json.JSONDecodeError, AttributeError):
            pass

    return ""


def extract_basic_info(soup):
    """Extract name, designation, specialization, phone, email."""
    info = {
        "name": "",
        "designation": "",
        "specialization": "",
        "phone": "",
        "email": "",
    }

    # Name: h2 heading (pick the first visible one in the main content area)
    headings = soup.find_all("h2", class_="elementor-heading-title")
    for h in headings:
        parent = h.find_parent("div", class_="elementor-widget-heading")
        if parent:
            # Skip hidden elements (mobile-only duplicates)
            classes = " ".join(parent.get("class", []))
            if "elementor-hidden-desktop" not in classes:
                text = h.get_text(strip=True)
                if text and len(text) > 2:
                    info["name"] = text
                    break

    # If no visible heading found, try any h2
    if not info["name"]:
        for h in headings:
            text = h.get_text(strip=True)
            if text and len(text) > 2:
                info["name"] = text
                break

    # Basic info from icon list (graduation, building, phone, email icons)
    # Find the icon list widget that has the faculty basic info
    icon_lists = soup.find_all(
        "div", class_="elementor-widget-icon-list"
    )

    for widget in icon_lists:
        classes = " ".join(widget.get("class", []))
        # Skip hidden widgets and social link widgets
        if "elementor-hidden-desktop" in classes:
            continue
        if "elementor-icon-list--layout-inline" in classes:
            continue

        items = widget.find_all("li", class_="elementor-icon-list-item")
        texts = []
        for item in items:
            span = item.find("span", class_="elementor-icon-list-text")
            if span:
                text = span.get_text(strip=True)
                if text:
                    texts.append(text)

        # Match texts to fields based on position and content patterns
        if len(texts) >= 1 and not info["designation"]:
            # First item is usually designation + department
            info["designation"] = texts[0]
        if len(texts) >= 2 and not info["specialization"]:
            info["specialization"] = texts[1]
        if len(texts) >= 3:
            for t in texts[2:]:
                # Phone numbers
                if re.match(r"^[\d\s\-\+\(\)]{7,}$", t) and not info["phone"]:
                    info["phone"] = t
                # Email
                elif "@" in t and not info["email"]:
                    info["email"] = t

    return info


def extract_campus_info(soup):
    """Extract department, college, campus from faculty-cdc div."""
    info = {"department": "", "college": "", "campus": ""}

    cdc_div = soup.find("div", class_="faculty-cdc")
    if cdc_div:
        links = cdc_div.find_all("a")
        texts = [a.get_text(strip=True) for a in links if a.get_text(strip=True)]

        if len(texts) >= 1:
            info["department"] = texts[0]
        if len(texts) >= 2:
            info["college"] = texts[1]
        if len(texts) >= 3:
            info["campus"] = texts[2]

    return info


def extract_text_field(soup, label):
    """Extract text following a bold label like EXPERIENCE or RESEARCH INTEREST."""
    for widget in soup.find_all(
        "div", class_="elementor-widget-text-editor"
    ):
        container = widget.find("div", class_="elementor-widget-container")
        if not container:
            continue

        text = container.get_text(" ", strip=True)
        if label.upper() in text.upper():
            # Remove the label prefix
            pattern = re.compile(
                re.escape(label) + r"\s*:\s*", re.IGNORECASE
            )
            cleaned = pattern.sub("", text).strip()
            return cleaned

    return ""


def extract_bio(soup):
    """Extract bio/personal summary paragraph."""
    for widget in soup.find_all(
        "div", class_="elementor-widget-text-editor"
    ):
        parent = widget.find_parent("div", class_="elementor-column")
        if not parent:
            continue

        container = widget.find("div", class_="elementor-widget-container")
        if not container:
            continue

        # Skip widgets with labels (EXPERIENCE, RESEARCH INTEREST)
        text = container.get_text(" ", strip=True)
        if any(
            label in text.upper()
            for label in ["EXPERIENCE :", "RESEARCH INTEREST :"]
        ):
            continue

        # Look for substantial paragraphs that seem like bios
        paragraphs = container.find_all("p")
        for p in paragraphs:
            p_text = p.get_text(strip=True)
            if len(p_text) > 50:  # Bio should be reasonably long
                return p_text

    return ""


def extract_social_links(soup):
    """Extract social media / academic profile links."""
    links = {
        "linkedin": "",
        "google_scholar": "",
        "scopus": "",
        "researchgate": "",
        "orcid": "",
    }

    # Find inline icon lists (social links are usually inline)
    for widget in soup.find_all(
        "div", class_="elementor-widget-icon-list"
    ):
        classes = " ".join(widget.get("class", []))
        if "elementor-icon-list--layout-inline" not in classes:
            continue

        for item in widget.find_all("li"):
            a_tag = item.find("a")
            if not a_tag:
                continue
            href = a_tag.get("href", "").strip()
            if not href or href == "#":
                continue

            href_lower = href.lower()
            if "linkedin" in href_lower:
                links["linkedin"] = href
            elif "scholar.google" in href_lower:
                links["google_scholar"] = href
            elif "scopus" in href_lower:
                links["scopus"] = href
            elif "researchgate" in href_lower:
                links["researchgate"] = href
            elif "orcid" in href_lower:
                links["orcid"] = href

    return links


def extract_tabs(soup):
    """Extract tabbed content (education, publications, etc.)."""
    tabs_data = {}

    # Find all tab widgets with faculty-specific tabs
    tab_widgets = soup.find_all(
        "div", class_="elementor-widget-tabs"
    )

    for widget in tab_widgets:
        # Get tab titles
        titles = widget.find_all(
            "div", class_="elementor-tab-desktop-title"
        )
        contents = widget.find_all(
            "div", class_="elementor-tab-content"
        )

        title_map = {}
        for title_div in titles:
            tab_num = title_div.get("data-tab", "")
            title_text = title_div.get_text(strip=True).lower()
            if tab_num and title_text:
                title_map[tab_num] = title_text

        for content_div in contents:
            tab_num = content_div.get("data-tab", "")
            title = title_map.get(tab_num, "")

            if not title:
                continue

            # Check if this is a faculty detail tab
            is_faculty_tab = any(
                expected in title for expected in EXPECTED_TABS
            )
            if not is_faculty_tab:
                continue

            # Normalize tab name
            tab_key = title.strip()
            for expected in EXPECTED_TABS:
                if expected in tab_key:
                    tab_key = expected.replace(" ", "_")
                    break

            # Extract content
            if tab_key == "education":
                tabs_data[tab_key] = extract_education_table(content_div)
            else:
                # Get text content, preserving some structure
                text = content_div.get_text("\n", strip=True)
                if text:
                    tabs_data[tab_key] = text

    return tabs_data


def extract_education_table(content_div):
    """Parse education table into structured data."""
    education = []
    table = content_div.find("table")
    if not table:
        # Might be in text format
        text = content_div.get_text("\n", strip=True)
        return text if text else []

    rows = table.find_all("tr")
    headers = []
    for i, row in enumerate(rows):
        cells = row.find_all(["th", "td"])
        if i == 0:
            # Header row
            headers = [c.get_text(strip=True).lower() for c in cells]
            continue

        values = [c.get_text(strip=True) for c in cells]
        if headers and len(values) == len(headers):
            education.append(dict(zip(headers, values)))
        elif values:
            education.append(
                {
                    "degree": values[0] if len(values) > 0 else "",
                    "institute": values[1] if len(values) > 1 else "",
                    "specialisation": values[2] if len(values) > 2 else "",
                    "year": values[3] if len(values) > 3 else "",
                }
            )

    return education


def scrape_faculty_page(session, url, delay=1.5):
    """Scrape a single faculty profile page. Returns dict or None on failure."""
    try:
        resp = session.get(url, timeout=20)
        resp.raise_for_status()
    except requests.RequestException as e:
        log.error(f"Failed to fetch {url}: {e}")
        return None

    soup = BeautifulSoup(resp.text, "lxml")

    # Extract all data
    basic = extract_basic_info(soup)
    campus = extract_campus_info(soup)
    photo = extract_photo_url(soup)
    experience = extract_text_field(soup, "EXPERIENCE")
    research = extract_text_field(soup, "RESEARCH INTEREST")
    bio = extract_bio(soup)
    social = extract_social_links(soup)
    tabs = extract_tabs(soup)

    faculty = {
        "name": basic["name"],
        "photo_url": photo,
        "designation": basic["designation"],
        "specialization": basic["specialization"],
        "phone": basic["phone"],
        "email": basic["email"],
        "department": campus["department"],
        "college": campus["college"],
        "campus": campus["campus"],
        "experience": experience,
        "research_interest": research,
        "bio": bio,
        "profile_url": url,
        "social_links": social,
        "education": tabs.get("education", []),
        "publications": tabs.get("publications", ""),
        "awards": tabs.get("awards", ""),
        "workshops": tabs.get("workshops", ""),
        "work_experience": tabs.get("work_experience", ""),
        "memberships": tabs.get("memberships", ""),
        "responsibilities": tabs.get("responsibilities", ""),
    }

    return faculty


# =============================================================================
# Checkpoint / Resume Support
# =============================================================================
CHECKPOINT_FILE = "scraper_checkpoint.jsonl"


def load_checkpoint(output_dir):
    """Load previously scraped data from checkpoint file."""
    checkpoint_path = os.path.join(output_dir, CHECKPOINT_FILE)
    scraped = {}
    if os.path.exists(checkpoint_path):
        with open(checkpoint_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entry = json.loads(line)
                        url = entry.get("profile_url", "")
                        if url:
                            scraped[url] = entry
                    except json.JSONDecodeError:
                        continue
        log.info(f"Loaded {len(scraped)} entries from checkpoint")
    return scraped


def save_checkpoint(entry, output_dir):
    """Append a single entry to checkpoint file."""
    checkpoint_path = os.path.join(output_dir, CHECKPOINT_FILE)
    with open(checkpoint_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# =============================================================================
# Output Generation
# =============================================================================
def save_json(data, output_dir):
    """Save full data as pretty JSON."""
    path = os.path.join(output_dir, "faculty_data.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log.info(f"JSON saved: {path} ({len(data)} entries)")


def save_csv(data, output_dir):
    """Save flattened data as CSV."""
    path = os.path.join(output_dir, "faculty_data.csv")

    # CSV columns (social links flattened, education as JSON string)
    fieldnames = [
        "name",
        "photo_url",
        "designation",
        "specialization",
        "phone",
        "email",
        "department",
        "college",
        "campus",
        "experience",
        "research_interest",
        "bio",
        "profile_url",
        "linkedin",
        "google_scholar",
        "scopus",
        "researchgate",
        "orcid",
        "education",
        "publications",
        "awards",
        "workshops",
        "work_experience",
        "memberships",
        "responsibilities",
    ]

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()

        for entry in data:
            row = {**entry}

            # Flatten social links
            social = row.pop("social_links", {})
            row["linkedin"] = social.get("linkedin", "")
            row["google_scholar"] = social.get("google_scholar", "")
            row["scopus"] = social.get("scopus", "")
            row["researchgate"] = social.get("researchgate", "")
            row["orcid"] = social.get("orcid", "")

            # Serialize education list to JSON string for CSV
            edu = row.get("education", [])
            if isinstance(edu, list):
                row["education"] = json.dumps(edu, ensure_ascii=False)

            writer.writerow(row)

    log.info(f"CSV saved: {path} ({len(data)} entries)")


# =============================================================================
# Main Scraper Pipeline
# =============================================================================
def run_scraper(args):
    """Main scraper pipeline."""
    setup_logging(verbose=args.verbose)

    output_dir = args.output_dir
    os.makedirs(output_dir, exist_ok=True)

    proxies = []
    if args.proxies_file:
        if os.path.exists(args.proxies_file):
            with open(args.proxies_file, "r") as f:
                proxies = [line.strip() for line in f if line.strip()]
            log.info(f"Loaded {len(proxies)} proxies from {args.proxies_file}")
        else:
            log.warning(f"Proxies file {args.proxies_file} not found.")

    session = create_session(proxies)

    log.info("=" * 60)
    log.info("SRMF — SRM Faculty Data Scraper")
    log.info(f"Started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("=" * 60)

    # ---- Phase 1: URL Discovery ----
    urls = discover_faculty_urls(session)
    if not urls:
        log.error("No faculty URLs found. Exiting.")
        sys.exit(1)

    log.info(f"Total faculty URLs discovered: {len(urls)}")

    # Apply limit if specified
    if args.limit:
        urls = urls[: args.limit]
        log.info(f"Limited to {args.limit} URLs")

    # ---- Phase 2: Scrape Individual Pages ----
    log.info("=" * 60)
    log.info("PHASE 2: Scraping faculty pages")
    log.info("=" * 60)

    # Load checkpoint for resume
    scraped_data = {}
    if args.resume:
        scraped_data = load_checkpoint(output_dir)

    # Filter out already-scraped URLs
    urls_to_scrape = [u for u in urls if u not in scraped_data]
    if args.resume and len(urls) != len(urls_to_scrape):
        log.info(
            f"Resuming: {len(scraped_data)} already scraped, "
            f"{len(urls_to_scrape)} remaining"
        )

    success_count = 0
    fail_count = 0

    for url in tqdm(urls_to_scrape, desc="Scraping", total=len(urls_to_scrape)):
        faculty = scrape_faculty_page(session, url, delay=args.delay)
        if faculty:
            scraped_data[url] = faculty
            save_checkpoint(faculty, output_dir)
            success_count += 1
            log.debug(f"OK: {faculty['name']} — {url}")
        else:
            fail_count += 1
            log.warning(f"FAIL: {url}")

        time.sleep(args.delay)

    # ---- Phase 3: Generate Output ----
    log.info("=" * 60)
    log.info("PHASE 3: Generating output files")
    log.info("=" * 60)

    all_data = list(scraped_data.values())

    save_json(all_data, output_dir)
    save_csv(all_data, output_dir)

    # Summary
    log.info("=" * 60)
    log.info("SCRAPING COMPLETE")
    log.info(f"  Total URLs:     {len(urls)}")
    log.info(f"  Scraped:        {success_count} (this run)")
    log.info(f"  From checkpoint:{len(scraped_data) - success_count}")
    log.info(f"  Failed:         {fail_count}")
    log.info(f"  Output dir:     {output_dir}/")
    log.info("=" * 60)


# =============================================================================
# CLI
# =============================================================================
def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="SRMF — SRM Faculty Data Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scraper.py                    # Full scrape
  python scraper.py --limit 10         # Scrape first 10 faculty
  python scraper.py --delay 2          # 2 second delay between requests
  python scraper.py --resume           # Resume from checkpoint
  python scraper.py --output-dir data  # Custom output directory
        """,
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit number of faculty pages to scrape",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Delay between requests in seconds (default: 1.5)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="output",
        help="Output directory (default: output/)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from last checkpoint",
    )
    parser.add_argument(
        "--proxies-file",
        type=str,
        default=None,
        help="Path to a text file containing proxies (one per line, e.g., http://user:pass@ip:port) for IP rotation.",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose/debug logging",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_scraper(args)
