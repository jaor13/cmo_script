import argparse
import os
import re
import time
from urllib.parse import unquote, urljoin, urlparse

import cloudscraper
import pandas as pd
from bs4 import BeautifulSoup

URL = "https://ched.gov.ph/2015-ched-memorandum-orders"
DOWNLOAD_DIR = "ched_cmos_2015"
CSV_FILENAME = "ched_cmos_2015_summary.csv"
YEAR = "2015"


def infer_year_from_url(target_url: str) -> int:
    match = re.search(r"\b(20\d{2})\b", target_url)
    if match:
        return int(match.group(1))
    return int(YEAR)


def build_scraper() -> cloudscraper.CloudScraper:
    return cloudscraper.create_scraper(
        browser={
            "browser": "chrome",
            "platform": "windows",
            "desktop": True,
        }
    )


def ensure_download_dir(path: str) -> None:
    if not os.path.exists(path):
        os.makedirs(path)


def extract_cmo_number(text: str, href: str) -> str | None:
    text_match = re.search(r"(?i)CMO\s*(?:No\.?)?\s*(\d+)", text)
    if text_match:
        return text_match.group(1)

    href_match = re.search(r"(?i)CMO[-_ ]*(\d+)", href)
    if href_match:
        return href_match.group(1)

    return None


def split_cmo_number_and_title(
    raw_text: str,
    fallback_number: str | None,
    fallback_year: int,
) -> tuple[str, str, int, int]:
    normalized = re.sub(r"\s+", " ", raw_text).strip()
    match = re.search(r"(?i)CMO\s*No\.?\s*(\d+)\s*[.,]?\s*Series\s*of\s*(\d{4})", normalized)

    if match:
        cmo_seq = int(match.group(1))
        series_year = int(match.group(2))
        cmo_number_label = f"CMO No. {cmo_seq:02d}, Series of {series_year}"

        tail = normalized[match.end():].strip()
        cmo_title = re.sub(r"^[\-\u2013\u2014:|]+\s*", "", tail).strip()
        if not cmo_title:
            cmo_title = normalized

        return cmo_number_label, cmo_title, cmo_seq, series_year

    cmo_seq = int(fallback_number) if fallback_number and fallback_number.isdigit() else 0
    series_year = fallback_year
    cmo_number_label = f"CMO No. {cmo_seq:02d}, Series of {series_year}"

    cmo_title = re.sub(
        r"(?i)^CMO\s*No\.?\s*\d+\s*(?:,\s*Series\s*of\s*\d{4})?\s*[\-\u2013\u2014:|]*\s*",
        "",
        normalized,
    ).strip()
    if not cmo_title:
        cmo_title = normalized

    return cmo_number_label, cmo_title, cmo_seq, series_year


def sanitize_filename(filename: str) -> str:
    cleaned = re.sub(r"[\\/*?:\"<>|]", "", filename)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = cleaned.rstrip(". ")
    return cleaned


def filename_from_content_disposition(content_disposition: str) -> str | None:
    utf8_match = re.search(r"filename\*=UTF-8''([^;]+)", content_disposition, flags=re.I)
    if utf8_match:
        return unquote(utf8_match.group(1).strip().strip('"'))

    standard_match = re.search(r'filename\s*=\s*"?([^";]+)"?', content_disposition, flags=re.I)
    if standard_match:
        return standard_match.group(1).strip()

    return None


def resolve_original_filename(
    download_url: str,
    content_disposition: str,
    cmo_number: str,
    fallback_year: int,
) -> str:
    candidate = filename_from_content_disposition(content_disposition)
    if not candidate:
        candidate = os.path.basename(urlparse(download_url).path)
        candidate = unquote(candidate)

    candidate = sanitize_filename(candidate)
    if not candidate:
        candidate = f"{fallback_year}-CMO-NO{cmo_number}.pdf"

    if not candidate.lower().endswith(".pdf"):
        candidate = f"{candidate}.pdf"

    return candidate


def extract_cmo_number_from_filename(filename: str) -> int | None:
    patterns = [
        r"(?i)CMO[\s._-]*No[\s._-]*(\d+)",
        r"(?i)CMO[\s._-]*(\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, filename)
        if match:
            return int(match.group(1))
    return None


def filename_without_extension(filename: str) -> str:
    base, _ = os.path.splitext(filename)
    return base


def build_existing_file_index(download_dir: str) -> dict[int, str]:
    index: dict[int, str] = {}
    if not os.path.exists(download_dir):
        return index

    for entry in os.listdir(download_dir):
        if not entry.lower().endswith(".pdf"):
            continue
        cmo_seq = extract_cmo_number_from_filename(entry)
        if cmo_seq is None:
            continue
        index.setdefault(cmo_seq, entry)

    return index


def parse_cookie_header(cookie_header: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for item in cookie_header.split(";"):
        token = item.strip()
        if not token or "=" not in token:
            continue
        key, value = token.split("=", 1)
        cookies[key.strip()] = value.strip()
    return cookies


def fetch_page(
    scraper: cloudscraper.CloudScraper,
    target_url: str,
    html_file: str | None,
) -> BeautifulSoup | None:
    print(f"Fetching webpage: {target_url}")
    response = scraper.get(target_url, timeout=30)

    if response.status_code == 200:
        print("Webpage loaded directly. Parsing links...\n")
        return BeautifulSoup(response.content, "html.parser")

    print("Failed to retrieve webpage.")
    print(f"Status code: {response.status_code}")

    if response.status_code == 403 and "Just a moment" in response.text:
        print("Cloudflare challenge detected.")

    if html_file:
        try:
            with open(html_file, "r", encoding="utf-8", errors="ignore") as file_handle:
                html = file_handle.read()
            print(f"Using local HTML fallback: {html_file}\n")
            return BeautifulSoup(html, "html.parser")
        except OSError as exc:
            print(f"Could not read html file '{html_file}': {exc}")
            return None

    print(
        "Tip: Open the page in your normal browser and save it as HTML, then rerun with --html-file."
    )
    print(
        "Example: python ched_scraper.py --html-file ched_2015_page.html"
    )
    return None


def download_pdfs(
    soup: BeautifulSoup,
    scraper: cloudscraper.CloudScraper,
    base_url: str,
    fallback_year: int,
    download_dir: str,
    request_delay: float,
    csv_only: bool,
) -> list[dict[str, str]]:
    cmo_data: list[dict[str, str]] = []
    seen_numbers: set[str] = set()
    existing_file_index = build_existing_file_index(download_dir)

    for link in soup.find_all("a", href=True):
        href = link["href"]
        text = link.get_text(strip=True)

        is_candidate = (
            "wp-content/uploads" in href
            or ".pdf" in href.lower()
            or "cmo" in text.lower()
        )
        if not is_candidate:
            continue

        cmo_number = extract_cmo_number(text, href)
        if not cmo_number or cmo_number in seen_numbers:
            continue

        cmo_title_raw = text
        if len(cmo_title_raw) < 10:
            parent_row = link.find_parent("tr")
            if parent_row:
                cmo_title_raw = parent_row.get_text(separator=" | ", strip=True)

        cmo_title_raw = cmo_title_raw.replace("\n", " ").replace("\r", "").strip()
        cmo_number_label, cmo_title, cmo_seq, series_year = split_cmo_number_and_title(
            cmo_title_raw,
            cmo_number,
            fallback_year,
        )
        unique_key = f"{series_year}-{cmo_seq:04d}"
        if unique_key in seen_numbers:
            continue

        download_url = urljoin(base_url, href)

        existing_file = existing_file_index.get(cmo_seq, "")
        if csv_only:
            cmo_data.append(
                {
                    "CMO Number": cmo_number_label,
                    "CMO Title": cmo_title,
                    "Series Year": str(series_year),
                    "Filename": filename_without_extension(existing_file),
                    "Source URL": download_url,
                    "CMO Sort": cmo_seq,
                }
            )
            seen_numbers.add(unique_key)
            continue

        if existing_file:
            print(f"Skipping {cmo_number_label} (already in folder: {existing_file})")
            cmo_data.append(
                {
                    "CMO Number": cmo_number_label,
                    "CMO Title": cmo_title,
                    "Series Year": str(series_year),
                    "Filename": filename_without_extension(existing_file),
                    "Source URL": download_url,
                    "CMO Sort": cmo_seq,
                }
            )
            seen_numbers.add(unique_key)
            continue

        print(f"Downloading {cmo_number_label}...")
        try:
            pdf_response = scraper.get(download_url, stream=True, timeout=30)
            if pdf_response.status_code == 200:
                original_name = resolve_original_filename(
                    download_url,
                    pdf_response.headers.get("content-disposition", ""),
                    cmo_number,
                    fallback_year,
                )
                filepath = os.path.join(download_dir, original_name)
                filename = os.path.basename(filepath)

                with open(filepath, "wb") as file_handle:
                    for chunk in pdf_response.iter_content(chunk_size=1024):
                        if chunk:
                            file_handle.write(chunk)

                cmo_data.append(
                    {
                        "CMO Number": cmo_number_label,
                        "CMO Title": cmo_title,
                        "Series Year": str(series_year),
                        "Filename": filename_without_extension(filename),
                        "Source URL": download_url,
                        "CMO Sort": cmo_seq,
                    }
                )
                seen_numbers.add(unique_key)
                print(f" -> Saved as {filename}")
            else:
                print(f" -> Failed to download (status: {pdf_response.status_code})")
        except Exception as exc:
            print(f" -> Error downloading {download_url}: {exc}")

        time.sleep(request_delay)

    return cmo_data


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download CHED 2015 CMO PDFs with Cloudflare-aware fallbacks."
    )
    parser.add_argument(
        "--url",
        default=URL,
        help="Target CHED memo listing URL.",
    )
    parser.add_argument(
        "--year",
        type=int,
        help="Fallback series year used when title text has no explicit year (default: inferred from URL).",
    )
    parser.add_argument(
        "--download-dir",
        help="Folder where PDFs are stored/downloaded (default: ched_cmos_<year>).",
    )
    parser.add_argument(
        "--csv-file",
        help="Output summary filename (default: ched_cmos_<year>_summary.csv).",
    )
    parser.add_argument(
        "--html-file",
        help="Path to a browser-saved HTML file of the CHED page for fallback parsing.",
    )
    parser.add_argument(
        "--cookie",
        help="Optional raw Cookie header copied from browser (improves access to protected links).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Delay between PDF requests in seconds (default: 2.0).",
    )
    parser.add_argument(
        "--csv-only",
        action="store_true",
        help="Rebuild CSV from page links and existing PDFs without downloading files.",
    )
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    working_year = args.year if args.year else infer_year_from_url(args.url)
    download_dir = args.download_dir if args.download_dir else f"ched_cmos_{working_year}"
    csv_filename = args.csv_file if args.csv_file else f"ched_cmos_{working_year}_summary.csv"

    ensure_download_dir(download_dir)

    print("Initializing scraper...")
    scraper = build_scraper()

    if args.cookie:
        cookies = parse_cookie_header(args.cookie)
        scraper.cookies.update(cookies)
        print(f"Loaded {len(cookies)} cookie values from --cookie.")

    soup = fetch_page(scraper, args.url, args.html_file)
    if soup is None:
        return

    cmo_data = download_pdfs(
        soup,
        scraper,
        base_url=args.url,
        fallback_year=working_year,
        download_dir=download_dir,
        request_delay=max(args.delay, 0.0),
        csv_only=args.csv_only,
    )

    if not cmo_data:
        print("\nNo CMO PDFs were downloaded.")
        print("If links were found but blocked, rerun with --cookie from your browser session.")
        return

    df = pd.DataFrame(cmo_data)
    df["Series Year"] = pd.to_numeric(df["Series Year"], errors="coerce")
    df["CMO Sort"] = pd.to_numeric(df["CMO Sort"], errors="coerce")
    df = df.sort_values(by=["Series Year", "CMO Sort"])
    df = df[["CMO Number", "CMO Title", "Series Year", "Filename"]]
    df.to_csv(
        csv_filename,
        index=False,
        encoding="utf-8",
        sep=";",
    )

    if args.csv_only:
        missing = int((df["Filename"] == "").sum())
        print(f"\nCSV rebuilt with {len(cmo_data)} CMOs (missing local PDF file for {missing}).")
    else:
        print(f"\nSuccessfully processed {len(cmo_data)} CMOs.")
    print(f"CSV summary saved to: {csv_filename}")
    print(f"PDF folder: {os.path.abspath(download_dir)}")


if __name__ == "__main__":
    main()
