"""Scraper parser test on an offline copy of a search-result page (no internet needed)."""
import csv

from ml.cleaning import clean, parse_raw
from scraper.scrape_pbazaar import FIELDS, parse_cards

# Two listing cards, text exactly as pbazaar shows it (taken from the team's raw export)
PAGE = """<html><body>
<div class="item-box"><img src="https://pbazaar.com/content/images/thumbs/0309957_-_245.jpeg">
  <div>ID: 210611</div><div>Location: Kalabagan ,Dhaka</div><div>Apartment</div>
  <div>More Details</div><div>Property ID: 210611</div>
  <div>Sale Price:</div><div>10,000.00৳ /sft</div>
  <div>1476 sft</div><div>3 Bed(s)</div><div>3 Bath</div><div>No Parking</div></div>
<div class="item-box"><img src="https://pbazaar.com/content/images/thumbs/0309151_sagor_245.png">
  <div>ID: 210372</div><div>Location: Gulshan 2 ,Dhaka</div><div>Apartment</div>
  <div>Sale Price:</div><div>18,520.00৳ /sft</div>
  <div>2700 sft</div><div>3 Bed(s)</div><div>4 Bath</div><div>2 Parking(s)</div></div>
<div class="item-box">
  <div>ID: 210380</div><div>Location: Mirpur ,Dhaka</div><div>Apartment</div>
  <div>Sale Price:</div><div>Negotiable</div>
  <div>1300 sft</div><div>3 Bed(s)</div><div>3 Bath</div><div>No Parking</div></div>
</body></html>"""


def test_parse_cards():
    rows = parse_cards(PAGE, "https://pbazaar.com/en/apartment-for-sale?pagenumber=1")
    assert [r["property_id"] for r in rows] == ["210611", "210372", "210380"]
    first = rows[0]
    assert first["location"] == "Kalabagan ,Dhaka"
    assert first["size"] == "1476 sft"
    assert first["price"] == "10,000.00৳ /sft"
    assert (first["bedrooms"], first["bathrooms"], first["parking"]) == ("3 Bed(s)", "3 Bath", "No Parking")
    assert rows[1]["parking"] == "2 Parking(s)"
    assert rows[2]["price"] == "Negotiable"


def test_scraper_csv_goes_through_cleaning(tmp_path):
    rows = parse_cards(PAGE, "page-1")
    path = tmp_path / "scraped.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    tidy = parse_raw(path)
    assert tidy.loc[0, "area"] == "Kalabagan" and tidy.loc[0, "city"] == "Dhaka"
    assert tidy.loc[0, "price_bdt"] == 10_000 * 1476
    _, rejected, log = clean(tidy)
    assert "price is 'Negotiable' / missing" in set(rejected["reject_reason"])
