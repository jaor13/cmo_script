# CHED CMO Scraper (Local Run)

This project downloads CHED CMO PDF files and generates a clean summary CSV.
It is designed to run locally because CHED often blocks direct automated traffic with Cloudflare.

## Files in This Repo

- `ched_scraper.py`: main scraper script
- `requirements.txt`: Python dependencies
- `README.md`: setup and usage guide

## 1) Install Python

1. Download Python from https://www.python.org/downloads/
2. Install it.
3. On Windows, check **Add python.exe to PATH** during setup.

## 2) Install Dependencies

From the project folder:

```powershell
pip install -r requirements.txt
```

## 3) Save the CHED Page as HTML (Important)

When the script gets `403` from Cloudflare, use local HTML fallback:

1. Open the CHED page in your browser.
2. Wait until the page fully loads.
3. Save page as HTML into this folder.

Recommended filenames:

- `Commission on Higher Education.html` for 2015
- `Commission on Higher Education_2016.html` for 2016

## 4) Run Full Download + CSV

### 2015

```powershell
python ched_scraper.py --url "https://ched.gov.ph/2015-ched-memorandum-orders" --html-file "Commission on Higher Education.html" --year 2015 --download-dir "ched_cmos_2015" --csv-file "ched_cmos_2015_summary.csv" --delay 0
```

### 2016

```powershell
python ched_scraper.py --url "https://ched.gov.ph/2016-ched-memorandum-orders" --html-file "Commission on Higher Education_2016.html" --year 2016 --download-dir "ched_cmos_2016" --csv-file "ched_cmos_2016_summary.csv" --delay 0
```

## 5) CSV-Only Rebuild (No Download)

Use this when PDFs are already downloaded and you only need to refresh CSV.

### 2015

```powershell
python ched_scraper.py --url "https://ched.gov.ph/2015-ched-memorandum-orders" --html-file "Commission on Higher Education.html" --year 2015 --csv-only --download-dir "ched_cmos_2015" --csv-file "ched_cmos_2015_summary.csv"
```

### 2016

```powershell
python ched_scraper.py --url "https://ched.gov.ph/2016-ched-memorandum-orders" --html-file "Commission on Higher Education_2016.html" --year 2016 --csv-only --download-dir "ched_cmos_2016" --csv-file "ched_cmos_2016_summary.csv"
```

## Output Format

CSV columns:

- `CMO Number`
- `CMO Title`
- `Series Year`
- `Filename`

Notes:

- `Filename` in CSV excludes `.pdf` extension.
- CSV uses `;` as separator for easier reading when titles contain commas.

## Optional: Cookie Fallback

If download links still fail, pass browser cookies:

```powershell
python ched_scraper.py --url "https://ched.gov.ph/2016-ched-memorandum-orders" --html-file "Commission on Higher Education_2016.html" --year 2016 --download-dir "ched_cmos_2016" --csv-file "ched_cmos_2016_summary.csv" --cookie "cf_clearance=...; __cf_bm=..."
```

## Troubleshooting

- If running from `C:\Users\Acer\Downloads`, call script as `python .\cmo\ched_scraper.py ...`
- If running inside `C:\Users\Acer\Downloads\cmo`, call script as `python ched_scraper.py ...`
- If interrupted, rerun the same command. Existing files are reused and CSV is regenerated.
