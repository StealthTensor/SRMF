# SRMF — SRM Faculty Data Scraper

[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A robust and scalable web scraper designed to extract comprehensive faculty data from SRMIST ([srmist.edu.in/staff-finder/](https://www.srmist.edu.in/staff-finder/)). Extracts rich profile information including contact details, academic credentials, research interests, publications, awards, and professional experience into clean JSON and CSV formats.

---

## Features

- **Multi-Strategy URL Discovery**: Discovers faculty profile links via sitemaps, AJAX endpoints, and department-level crawling.
- **Comprehensive Data Extraction**: Parses individual faculty profile pages for detailed academic and contact attributes.
- **Resume-Capable**: Supports checkpointing (`.jsonl`) to seamlessly resume interrupted scraping sessions.
- **Polite & Rate-Limited**: Configurable request delays to avoid server overload and ensure compliance with polite scraping practices.
- **Dual Output Support**: Exports structured data simultaneously to formatted `JSON` and flattened `CSV` files.
- **Real-Time Progress Tracking**: Integrated `tqdm` progress bar with real-time status reporting.

---

## Quick Start

```bash
git clone https://github.com/YOUR_USERNAME/SRMF.git
cd SRMF
pip install -r requirements.txt
python scraper.py
```

---

## Usage

Run the scraper using Python CLI flags to customize execution:

- **Full Scrape**:
  ```bash
  python scraper.py
  ```
- **Limit Scrape Count** (e.g., scrape first 10 profiles):
  ```bash
  python scraper.py --limit 10
  ```
- **Set Request Delay** (default: `1.5` seconds):
  ```bash
  python scraper.py --delay 2
  ```
- **Custom Output Directory**:
  ```bash
  python scraper.py --output-dir ./my_output
  ```
- **Resume from Last Checkpoint**:
  ```bash
  python scraper.py --resume
  ```

---

## Output

Scraped data is saved to the designated `--output-dir` (default: `./output/`) in two distinct formats:

1. **`srm_faculty_data.json`**: Full structured document containing nested lists for education, publications, awards, workshops, work experience, memberships, responsibilities, and social links.
2. **`srm_faculty_data.csv`**: Tabular export with complex list/dict data flattened or JSON-encoded for easy import into database systems or spreadsheet software.

---

## Data Fields

| Field | Description |
| :--- | :--- |
| `name` | Faculty name |
| `photo_url` | Profile photo URL |
| `designation` | Position/title |
| `specialization` | Area of specialization |
| `phone` | Contact number |
| `email` | Email address |
| `department` | Department name |
| `college` | College name |
| `campus` | Campus name |
| `experience` | Years of experience |
| `research_interest` | Research projects/interests |
| `bio` | Personal bio/summary |
| `profile_url` | Source URL |
| `social_links` | LinkedIn, Google Scholar, Scopus, ResearchGate |
| `education` | Degree, Institute, Specialisation, Year |
| `publications` | Publications list |
| `awards` | Awards & achievements |
| `workshops` | Workshops/Seminars/Conferences |
| `work_experience` | Work history |
| `memberships` | Professional memberships |
| `responsibilities` | Administrative responsibilities |

---

## Disclaimer

This repository and tool are developed **for educational and research purposes only**. Users are responsible for ensuring compliance with SRMIST website terms of service, robots.txt directives, and applicable data collection laws.

---

## License

Distributed under the [MIT License](LICENSE). Copyright © 2025 SRMF Contributors.
