# SCRAPIFY — Smart Web Scraper for Headlines & Quotes

> **"Extract. Organize. Discover."**

SCRAPIFY is a full-stack Python & Flask web scraping platform featuring a 3D purple-and-orange glassmorphic SaaS interface, an intro video showcase, live HTML inspection, SSRF-protected HTTP requests, and structured TXT, JSON, and CSV exports.

## Features

1. **HTTP Requests Handling**: Safe URL validation, SSRF & private IP blocking, redirect validation, 10s timeouts, and 5 MB response limits.
2. **HTML Tag Inspection & Extraction**: BeautifulSoup4 (`lxml`) extraction for technology headlines (`h1`–`h3`), quotes & authors, and custom CSS selectors.
3. **Structured Exports**: Clean `TXT`, `JSON`, and `CSV` downloads with persistent extraction history and saved collections.
4. **Sample Demo Mode**: Test the entire pipeline offline using bundled sample HTML.

## Technology Stack

- **Backend**: Python 3.11+, Flask, Requests, BeautifulSoup4, lxml
- **Frontend**: HTML5, CSS3 (3D Glassmorphism, Purple-Orange Gradient), Vanilla JavaScript

## Installation & Running

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Running Tests

```bash
pytest -v
```
