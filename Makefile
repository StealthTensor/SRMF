.PHONY: help install scrape scrape-test clean

help:
	@echo "SRMF - SRM Faculty Data Scraper"
	@echo ""
	@echo "Available commands:"
	@echo "  make install     - Install Python dependencies"
	@echo "  make scrape      - Run the full scraper"
	@echo "  make scrape-test - Run a quick test scrape (limit 3)"
	@echo "  make clean       - Remove all scraped data and logs"

install:
	pip install -r requirements.txt

scrape:
	python3 scraper.py --resume

scrape-test:
	python3 scraper.py --limit 3 --verbose

clean:
	rm -rf output/*.json output/*.csv
	rm -f scraper_checkpoint.jsonl scraper.log
	@echo "Cleaned output directory and logs."
