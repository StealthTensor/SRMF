# SRMF

A Python script that reads the public staff pages of SRM (srmist.edu.in) and saves the profiles as JSON, CSV or an SQLite database.

## What it does

- **Finds the pages:** it looks in the site's sitemap first. If that is empty, it tries the site's own search, then each department, then the links on the staff finder page.
- **Reads each page:** name, position, department, college, campus, research interest, education, publications, awards and the other tabs on the profile, plus the contact details shown there.
- **Saves the result:** `faculty_data.json` with everything, and `faculty_data.csv` for a spreadsheet, both in `output/`.
- **Continues after a stop:** every finished page is written to a checkpoint file, and `--resume` skips those pages.

## How it works

- [`scraper.py`](scraper.py) does all of the above. It opens pages with `cloudscraper`, a library that acts like a normal browser, because the site turns away plain scripts.
- [`export_to_db.py`](export_to_db.py) turns the JSON file into an SQLite database.
- [`Makefile`](Makefile) has short names for the usual commands.

## Run it

```bash
git clone https://github.com/StealthTensor/SRMF.git
cd SRMF
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python scraper.py --limit 3 --delay 3
python export_to_db.py
```

| Option | What it does |
|---|---|
| `--limit 3` | Stops after three pages |
| `--delay 3` | Waits three seconds between pages (1.5 if you leave it out) |
| `--resume` | Continues where the last run stopped |
| `--output-dir data` | Saves somewhere else |

`python scraper.py --help` lists the rest.

## Limits

- The result contains names, phone numbers and email addresses of real people. No scraped data is in this repo, and you should not publish yours or use it for mass mail.
- The script does not read the site's `robots.txt` or terms. Check both, and ask the university, before you run it.
- It depends on how the site's pages are built. When the site changes, fields come out empty.
- For this page I tested the page reader and the export on one made-up profile. I did not run it against the live site again.
- `make clean` leaves the checkpoint file in `output/`.
- This is not an official SRM project.

## Licence

[MIT](LICENSE)
