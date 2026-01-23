#!/usr/bin/env python3
"""
Ingest approved sources: fetch, extract, version, and normalize.
Deterministic pipeline with versioning based on content hash.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import hashlib
import json
import sys
import time
import re
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
from urllib.parse import urlparse
import random

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    import requests
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False
    print("Warning: beautifulsoup4 not installed. HTML extraction will be limited.", file=sys.stderr)
    print("Install with: pip install beautifulsoup4", file=sys.stderr)

try:
    import pdfplumber
except ImportError:
    pdfplumber = None
    print("Warning: pdfplumber not installed. PDF extraction will be limited.", file=sys.stderr)

# Try to import Playwright for browser-based fetching (bypasses bot protection)
try:
    from playwright.sync_api import sync_playwright, Browser, Page
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False
    print("Warning: playwright not installed. Browser-based fetching unavailable.", file=sys.stderr)
    print("Install with: pip install playwright && playwright install chromium", file=sys.stderr)

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os

# Import utilities (handle both relative and absolute imports)
try:
    from .utils import ensure_utf8_output
except ImportError:
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import ensure_utf8_output


def calculate_hash(content: bytes) -> str:
    """Calculate SHA-256 hash of content."""
    return hashlib.sha256(content).hexdigest()


BOT_PROTECTED_DOMAINS = {
    "ciro.ca",
    "www.ciro.ca",
    "ocri.ca",
    "www.ocri.ca",
    "lautorite.qc.ca",
    "www.lautorite.qc.ca",
    "canada.ca",
    "www.canada.ca",
    "spglobal.com",
    "www.spglobal.com",
    "msci.com",
    "www.msci.com",
    "ftserussell.com",
    "www.ftserussell.com",
    "ice.com",
    "www.ice.com",
    "cpacanada.ca",
    "www.cpacanada.ca",
    "chairegestiondesrisques.hec.ca",
    "canada.ca",
    "www.canada.ca"
}


def get_browser_headers(url: str) -> Dict[str, str]:
    """
    Generate realistic browser headers to avoid bot detection.
    
    Uses different headers for different domains to appear more natural.
    """
    domain = urlparse(url).netloc.lower()
    
    # Base headers that most browsers send
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'en-US,en;q=0.9,fr;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'DNT': '1',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
        'Sec-Fetch-User': '?1',
        'Cache-Control': 'max-age=0'
    }
    
    # Add referer for internal links (helps with some sites)
    if domain:
        headers['Referer'] = f'https://{domain}/'
    
    return headers


def discover_alternative_url_from_page(url: str, session: Optional[requests.Session] = None, browser: Optional[Browser] = None) -> Optional[str]:
    """
    Discover alternative URL by fetching the parent page (without /download) and finding PDF links.
    
    For OCRI/CIRO media URLs like:
    - https://www.ocri.ca/media/9231/download?inline=
    Try: https://www.ocri.ca/media/9231
    Then parse the page to find links to PDF files in /sites/default/files/
    
    Args:
        url: Original media download URL
        session: Optional requests session
        browser: Optional browser for bypassing protection
    
    Returns:
        Alternative URL if found, None otherwise
    """
    # Remove /download and query parameters to get parent page
    parent_url = re.sub(r'/download.*$', '', url)
    
    # Only try if it's actually a different URL
    if parent_url == url:
        return None
    
    content = None
    
    # Try with requests first
    try:
        headers = get_browser_headers(parent_url)
        use_session = session if session else requests.Session()
        
        response = use_session.get(parent_url, headers=headers, timeout=10, allow_redirects=True)
        
        if response.status_code == 200:
            content = response.text
    except:
        pass
    
    # If requests failed and browser is available, try with browser
    if not content and browser and HAS_PLAYWRIGHT:
        try:
            context = browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                locale='fr-CA',
                timezone_id='America/Toronto'
            )
            page = context.new_page()
            response = page.goto(parent_url, wait_until='domcontentloaded', timeout=10000)
            if response and response.status == 200:
                content = page.content()
            context.close()
        except:
            pass
    
    if not content:
        return None
    
    # Parse HTML to find PDF links
    # Look for links to /sites/default/files/...pdf
    pdf_pattern = r'href=["\']([^"\']*sites/default/files/[^"\']*\.pdf[^"\']*)["\']'
    matches = re.findall(pdf_pattern, content, re.IGNORECASE)
    
    if matches:
        # Get the first match and make it absolute if needed
        alt_url = matches[0]
        if alt_url.startswith('/'):
            from urllib.parse import urljoin
            alt_url = urljoin(parent_url, alt_url)
        elif not alt_url.startswith('http'):
            from urllib.parse import urljoin
            alt_url = urljoin(parent_url, alt_url)
        
        return alt_url
    
    # Also try looking for direct file links in the page
    # Some pages might have the file path in data attributes or other places
    file_pattern = r'sites/default/files/([^"\'>\s]+\.pdf)'
    file_matches = re.findall(file_pattern, content, re.IGNORECASE)
    if file_matches:
        from urllib.parse import urljoin
        base_url = urlparse(parent_url).scheme + "://" + urlparse(parent_url).netloc
        alt_url = f"{base_url}/sites/default/files/{file_matches[0]}"
        return alt_url
    
    return None


def get_bankofcanada_fallback_url(url: str) -> Optional[str]:
    parsed = urlparse(url)
    if parsed.netloc.lower() != "static.bankofcanada.ca":
        return None
    path = parsed.path.lstrip("/")
    if not path:
        return None
    return f"https://www.bankofcanada.ca/{path}"


def generate_alternative_urls(url: str, source: Optional[Dict] = None, session: Optional[requests.Session] = None, browser: Optional[Browser] = None) -> List[str]:
    """
    Generate alternative URLs for OCRI/CIRO media download links.
    
    Strategy:
    1. First, try to discover the alternative URL by fetching the parent page
    2. Fall back to known mappings
    3. Fall back to pattern-based generation
    
    Args:
        url: Original URL that failed
        source: Optional source metadata (for title/filename hints)
        session: Optional requests session for discovering URLs
    
    Returns:
        List of alternative URLs to try (most likely first)
    """
    alternatives = []
    
    # Strategy 1: Try to discover from parent page
    discovered_url = discover_alternative_url_from_page(url, session, browser)
    if discovered_url:
        alternatives.append(discovered_url)
        print(f"    [DISCOVERY] Found alternative URL from parent page: {discovered_url[:60]}...")
    
    # Known media ID to filename mappings
    known_mappings = {
        "9231": ("Guide-to-CIRO-Investment-Dealer-Categories-FR.pdf", "2024-09"),
        "31": ("document-31.pdf", None),  # Unknown, will try multiple dates
    }
    
    # Pattern: OCRI media downloads
    # https://www.ocri.ca/media/9231/download?inline=
    # -> https://www.ocri.ca/sites/default/files/2024-09/Guide-to-CIRO-Investment-Dealer-Categories-FR.pdf
    ocri_media_match = re.search(r'https?://www\.ocri\.ca/media/(\d+)/download', url)
    if ocri_media_match:
        media_id = ocri_media_match.group(1)
        
        # Check if we have a known mapping
        if media_id in known_mappings:
            filename, preferred_date = known_mappings[media_id]
            
            if preferred_date:
                # Try the known date first
                alt_url = f"https://www.ocri.ca/sites/default/files/{preferred_date}/{filename}"
                alternatives.append(alt_url)
            else:
                # Try to infer from title
                filename_hint = None
                if source:
                    title = source.get("title", "").lower()
                    if "catégories" in title or "categories" in title:
                        filename_hint = "Guide-to-CIRO-Investment-Dealer-Categories-FR.pdf"
                    elif "règles" in title or "rules" in title:
                        filename_hint = "Rules-for-Investment-Dealers-FR.pdf"
                
                # Try common date patterns (last 3 years, common months)
                from datetime import datetime
                current_year = datetime.now().year
                years = [current_year, current_year - 1, current_year - 2]
                months = ["09", "01", "03", "06", "12"]
                
                for year in years:
                    for month in months:
                        if filename_hint:
                            alt_url = f"https://www.ocri.ca/sites/default/files/{year}-{month}/{filename_hint}"
                            alternatives.append(alt_url)
                        else:
                            alt_url = f"https://www.ocri.ca/sites/default/files/{year}-{month}/{filename}"
                            alternatives.append(alt_url)
        else:
            # Unknown media ID - try to infer from title
            filename_hint = None
            if source:
                title = source.get("title", "").lower()
                if "catégories" in title or "categories" in title:
                    filename_hint = "Guide-to-CIRO-Investment-Dealer-Categories-FR.pdf"
                elif "règles" in title or "rules" in title:
                    filename_hint = "Rules-for-Investment-Dealers-FR.pdf"
            
            # Try common date patterns
            from datetime import datetime
            current_year = datetime.now().year
            years = [current_year, current_year - 1, current_year - 2]
            months = ["09", "01", "03", "06", "12"]
            
            for year in years:
                for month in months:
                    if filename_hint:
                        alt_url = f"https://www.ocri.ca/sites/default/files/{year}-{month}/{filename_hint}"
                        alternatives.append(alt_url)
                    else:
                        alt_url = f"https://www.ocri.ca/sites/default/files/{year}-{month}/document-{media_id}.pdf"
                        alternatives.append(alt_url)
    
    # Pattern: CIRO media downloads
    # https://www.ciro.ca/media/6326/download
    ciro_media_match = re.search(r'https?://www\.ciro\.ca/media/(\d+)/download', url)
    if ciro_media_match:
        media_id = ciro_media_match.group(1)
        
        # CIRO might use similar patterns
        from datetime import datetime
        current_year = datetime.now().year
        years = [current_year, current_year - 1, current_year - 2]
        months = ["09", "01", "03", "06", "12"]
        
        for year in years:
            for month in months:
                alt_url = f"https://www.ciro.ca/sites/default/files/{year}-{month}/document-{media_id}.pdf"
                alternatives.append(alt_url)
                # Also try English version
                alt_url_en = f"https://www.ciro.ca/sites/default/files/{year}-{month}/document-{media_id}-EN.pdf"
                alternatives.append(alt_url_en)
    
    return alternatives


def fetch_url_with_browser(url: str, browser: Browser, timeout: int = 30000) -> Optional[Dict]:
    """
    Fetch URL using a real browser (Playwright) to bypass bot protection.
    
    This method uses a real Chrome browser instance, which appears as a legitimate
    user session and can bypass Cloudflare and other bot protection systems.
    
    Handles both regular page loads and direct file downloads (PDFs, etc.).
    
    Args:
        url: URL to fetch
        browser: Playwright Browser instance
        timeout: Request timeout in milliseconds
    
    Returns:
        Dict with: content (bytes), content_type, http_status, headers, final_url
    """
    if not HAS_PLAYWRIGHT:
        return None
    
    try:
        # Create a new browser context (isolated session)
        context = browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            locale='fr-CA',  # French-Canadian locale
            timezone_id='America/Toronto',
            accept_downloads=True  # Enable downloads
        )
        
        page = context.new_page()
        
        # Check if this looks like a download URL (PDF, etc.)
        is_likely_download = (
            url.lower().endswith('.pdf') or 
            'download' in url.lower() or
            'inline=' in url.lower()
        )
        
        if is_likely_download:
            # For downloads, use request API instead of navigation
            try:
                # Use request context to fetch the file directly
                api_request = context.request
                response = api_request.get(url, timeout=timeout)
                
                if response.ok:
                    content = response.body()
                    headers = response.headers
                    content_type = headers.get('content-type', 'application/octet-stream')
                    
                    context.close()
                    
                    return {
                        "content": content,
                        "content_type": content_type,
                        "http_status": response.status,
                        "headers": dict(headers),
                        "final_url": url
                    }
                else:
                    # Request failed, fall through to regular navigation
                    print(f"    [BROWSER] Request API returned {response.status}, trying regular navigation", file=sys.stderr)
            except Exception as download_error:
                # If request API fails, try regular navigation
                print(f"    [BROWSER] Request API failed, trying regular navigation: {download_error}", file=sys.stderr)
                # Fall through to regular navigation
        
        # Regular page navigation (for HTML pages)
        response = page.goto(url, wait_until='networkidle', timeout=timeout)
        
        if not response:
            context.close()
            return None
        
        # Get response details
        status = response.status
        headers = response.headers
        final_url = page.url
        
        # Get content
        # For PDFs, we need to get the response body
        content_type_header = headers.get('content-type', '').lower()
        is_pdf_url = url.lower().endswith('.pdf')
        
        if 'pdf' in content_type_header or is_pdf_url:
            # For PDFs, get the response body directly
            content = response.body()
        else:
            # For HTML, get the page content
            content = page.content().encode('utf-8')
        
        context.close()
        
        return {
            "content": content,
            "content_type": headers.get("content-type", ""),
            "http_status": status,
            "headers": dict(headers),
            "final_url": final_url
        }
        
    except Exception as e:
        print(f"    ERROR: Browser fetch failed: {e}", file=sys.stderr)
        return None


def fetch_url(url: str, timeout: int = 30, max_retries: int = 3, retry_delay: float = 2.0, session: Optional[requests.Session] = None, browser: Optional[Browser] = None, source: Optional[Dict] = None) -> Optional[Dict]:
    """
    Fetch URL with retry logic and realistic browser headers.
    
    Uses session for cookie persistence and better bot detection avoidance.
    If 403 is encountered and browser is available, automatically retries with browser.
    
    Args:
        url: URL to fetch
        timeout: Request timeout in seconds
        max_retries: Maximum number of retry attempts
        retry_delay: Initial delay between retries (exponential backoff)
        session: Optional requests.Session for cookie persistence
        browser: Optional Playwright Browser instance for bypassing bot protection
    
    Returns:
        Dict with: content (bytes), content_type, http_status, headers, final_url
    """
    headers = get_browser_headers(url)
    
    # Use session if provided, otherwise create a temporary one
    use_session = session if session else requests.Session()
    should_close_session = session is None
    
    try:
        for attempt in range(max_retries):
            try:
                response = use_session.get(
                    url,
                    headers=headers,
                    timeout=timeout,
                    allow_redirects=True,
                    stream=False  # Don't stream for small files
                )
                
                # Handle 403 specifically - try browser and alternative URLs
                if response.status_code == 403:
                    # First, try alternative URLs (for OCRI/CIRO media downloads)
                    if source:
                        alt_urls = generate_alternative_urls(url, source, use_session, browser)
                        if alt_urls:
                            print(f"    Got 403, trying {len(alt_urls)} alternative URL(s)...")
                            for alt_url in alt_urls[:5]:  # Limit to first 5 alternatives
                                try:
                                    alt_response = use_session.get(alt_url, headers=headers, timeout=timeout)
                                    if alt_response.status_code == 200:
                                        print(f"    [ALTERNATIVE] Successfully fetched: {alt_url[:60]}...")
                                        return {
                                            "content": alt_response.content,
                                            "content_type": alt_response.headers.get("Content-Type", ""),
                                            "http_status": alt_response.status_code,
                                            "headers": dict(alt_response.headers),
                                            "final_url": alt_response.url
                                        }
                                except:
                                    continue
                    
                    # If alternatives failed, try browser
                    if browser and HAS_PLAYWRIGHT:
                        print(f"    Got 403, trying with browser (Chrome)...")
                        browser_result = fetch_url_with_browser(url, browser, timeout=timeout*1000)
                        if browser_result and browser_result.get("http_status") == 200:
                            print(f"    [BROWSER] Successfully fetched with Chrome browser")
                            return browser_result
                        else:
                            print(f"    [BROWSER] Browser fetch also failed")
                    
                    if attempt < max_retries - 1:
                        # Try with different approach on retry
                        wait_time = retry_delay * (2 ** attempt)  # Exponential backoff
                        print(f"    [RETRY {attempt + 1}/{max_retries}] Got 403, waiting {wait_time:.1f}s before retry...")
                        time.sleep(wait_time)
                        
                        # Try with slightly different headers
                        headers['User-Agent'] = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                        continue
                    else:
                        print(f"    ERROR: Persistent 403 error - site may require authentication or have strict bot protection")
                        return None
                
                response.raise_for_status()
                
                return {
                    "content": response.content,
                    "content_type": response.headers.get("Content-Type", ""),
                    "http_status": response.status_code,
                    "headers": dict(response.headers),
                    "final_url": response.url  # After redirects
                }
                
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 403:
                    # First, try alternative URLs (for OCRI/CIRO media downloads)
                    if source:
                        alt_urls = generate_alternative_urls(url, source, use_session, browser)
                        if alt_urls:
                            print(f"    Got 403, trying {len(alt_urls)} alternative URL(s)...")
                            for alt_url in alt_urls[:5]:  # Limit to first 5 alternatives
                                try:
                                    alt_response = use_session.get(alt_url, headers=headers, timeout=timeout)
                                    if alt_response.status_code == 200:
                                        print(f"    [ALTERNATIVE] Successfully fetched: {alt_url[:60]}...")
                                        return {
                                            "content": alt_response.content,
                                            "content_type": alt_response.headers.get("Content-Type", ""),
                                            "http_status": alt_response.status_code,
                                            "headers": dict(alt_response.headers),
                                            "final_url": alt_response.url
                                        }
                                except:
                                    continue
                    
                    # If alternatives failed, try browser
                    if browser and HAS_PLAYWRIGHT:
                        print(f"    Got 403, trying with browser (Chrome)...")
                        browser_result = fetch_url_with_browser(url, browser, timeout=timeout*1000)
                        if browser_result and browser_result.get("http_status") == 200:
                            print(f"    [BROWSER] Successfully fetched with Chrome browser")
                            return browser_result
                        else:
                            print(f"    [BROWSER] Browser fetch also failed")
                    
                    if attempt < max_retries - 1:
                        wait_time = retry_delay * (2 ** attempt)
                        print(f"    [RETRY {attempt + 1}/{max_retries}] HTTP {e.response.status_code}, waiting {wait_time:.1f}s...")
                        time.sleep(wait_time)
                        continue
                    else:
                        print(f"    ERROR: Failed after {max_retries} attempts: {e}", file=sys.stderr)
                        return None
                else:
                    if e.response.status_code == 404:
                        fallback_url = get_bankofcanada_fallback_url(url)
                        if fallback_url:
                            try:
                                alt_response = use_session.get(fallback_url, headers=headers, timeout=timeout)
                                if alt_response.status_code == 200:
                                    print(f"    [ALTERNATIVE] Successfully fetched: {fallback_url[:60]}...")
                                    return {
                                        "content": alt_response.content,
                                        "content_type": alt_response.headers.get("Content-Type", ""),
                                        "http_status": alt_response.status_code,
                                        "headers": dict(alt_response.headers),
                                        "final_url": alt_response.url
                                    }
                            except Exception:
                                pass

                    # Non-403 HTTP errors - don't retry
                    print(f"    ERROR: HTTP {e.response.status_code}: {e}", file=sys.stderr)
                    return None
                    
            except requests.exceptions.Timeout:
                if attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)
                    print(f"    [RETRY {attempt + 1}/{max_retries}] Timeout, waiting {wait_time:.1f}s...")
                    time.sleep(wait_time)
                    continue
                else:
                    print(f"    ERROR: Timeout after {max_retries} attempts", file=sys.stderr)
                    return None
                    
            except requests.exceptions.RequestException as e:
                if attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)
                    print(f"    [RETRY {attempt + 1}/{max_retries}] Request error: {e}, waiting {wait_time:.1f}s...")
                    time.sleep(wait_time)
                    continue
                else:
                    print(f"    ERROR: Failed after {max_retries} attempts: {e}", file=sys.stderr)
                    return None
        
        return None
        
    finally:
        if should_close_session:
            use_session.close()


def extract_text_from_html(html_content: bytes, url: str) -> str:
    """Extract main text content from HTML."""
    if not HAS_BS4:
        # Fallback: basic text extraction without BeautifulSoup
        try:
            text = html_content.decode('utf-8', errors='ignore')
            # Remove HTML tags with basic regex
            import re
            text = re.sub(r'<[^>]+>', '', text)
            return text
        except:
            return ""
    
    try:
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Remove script and style elements
        for script in soup(["script", "style", "nav", "header", "footer"]):
            script.decompose()
        
        # Try to find main content area
        main_content = soup.find('main') or soup.find('article') or soup.find('div', class_='content')
        
        if main_content:
            text = main_content.get_text(separator='\n', strip=True)
        else:
            # Fallback: get body text
            body = soup.find('body')
            if body:
                text = body.get_text(separator='\n', strip=True)
            else:
                text = soup.get_text(separator='\n', strip=True)
        
        # Clean up text
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        return '\n'.join(lines)
        
    except Exception as e:
        print(f"  WARNING: HTML extraction failed: {e}", file=sys.stderr)
        return ""


def extract_text_from_pdf(pdf_content: bytes) -> str:
    """Extract text from PDF content."""
    if not pdfplumber:
        return ""
    
    try:
        from io import BytesIO
        with pdfplumber.open(BytesIO(pdf_content)) as pdf:
            text_parts = []
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
            return '\n'.join(text_parts)
    except Exception as e:
        print(f"  WARNING: PDF extraction failed: {e}", file=sys.stderr)
        return ""


def normalize_text(text: str) -> str:
    """Normalize extracted text."""
    # Remove excessive whitespace
    lines = text.split('\n')
    normalized_lines = []
    
    for line in lines:
        cleaned = ' '.join(line.split())  # Collapse whitespace
        if cleaned:
            normalized_lines.append(cleaned)
        elif normalized_lines and normalized_lines[-1]:  # Preserve paragraph breaks
            normalized_lines.append('')
    
    return '\n'.join(normalized_lines)


def ingest_source(source: Dict, output_dir: Path, course: str, session: Optional[requests.Session] = None, browser: Optional[Browser] = None) -> Optional[Dict]:
    """
    Ingest a single source: fetch, hash, extract, normalize.
    
    Returns:
        Dict with document metadata including content_hash, extracted_text, etc.
    """
    url = source.get("url", "")
    source_id = source.get("source_id") or f"source_{hashlib.md5(url.encode()).hexdigest()[:8]}"
    
    print(f"  Fetching: {url[:60]}...")
    
    # Fetch with session for cookie persistence
    # Browser and alternative URLs will be tried automatically if 403 is encountered
    fetch_result = fetch_url(url, session=session, browser=browser, source=source)
    
    # If fetch failed completely, return None (no snippet fallback - we need full content)
    if not fetch_result:
        print(f"    ERROR: Fetch failed - full content required, snippet fallback disabled")
        return None
    
    content = fetch_result["content"]
    content_type = fetch_result["content_type"]
    http_status = fetch_result["http_status"]
    
    # Calculate hash
    content_hash = calculate_hash(content)
    
    # Check if we already have this version
    existing_doc_path = output_dir / "documents" / f"{source_id}_{content_hash[:8]}.json"
    if existing_doc_path.exists():
        print(f"    Already have this version (hash: {content_hash[:8]})")
        with open(existing_doc_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    # Extract text based on content type
    extracted_text = ""
    source_type = "html"
    
    # Check if content is PDF (from content-type or URL)
    is_pdf = 'pdf' in content_type.lower() or url.lower().endswith('.pdf')
    
    # Check content signature (PDFs start with %PDF) - more reliable than headers
    if isinstance(content, bytes) and len(content) >= 4:
        if content[:4] == b'%PDF':
            is_pdf = True
    
    if is_pdf:
        source_type = "pdf"
        extracted_text = extract_text_from_pdf(content)
        if not extracted_text:
            try:
                text_guess = content.decode('utf-8', errors='ignore') if isinstance(content, bytes) else str(content)
                if '<html' in text_guess.lower():
                    extracted_text = extract_text_from_html(text_guess.encode('utf-8'), url)
                else:
                    import re
                    stripped = re.sub(r'<[^>]+>', ' ', text_guess)
                    extracted_text = stripped
            except Exception:
                extracted_text = ""
    elif 'html' in content_type.lower() or content_type == "" or not is_pdf:
        source_type = "html"
        # Ensure content is bytes for HTML extraction
        if isinstance(content, str):
            html_bytes = content.encode('utf-8')
        else:
            html_bytes = content
        extracted_text = extract_text_from_html(html_bytes, url)
    else:
        # Try to extract as text
        try:
            if isinstance(content, bytes):
                extracted_text = content.decode('utf-8', errors='ignore')
            else:
                extracted_text = str(content)
        except:
            extracted_text = ""
    
    # Normalize
    normalized_text = normalize_text(extracted_text)

    if not normalized_text or len(normalized_text.strip()) < 200:
        print("    ERROR: Extracted text too short; treating as failed")
        return None
    
    # Save raw content (optional - can be large)
    raw_path = output_dir / "raw" / f"{source_id}_{content_hash[:8]}.bin"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(content)
    
    # Create document record
    document = {
        "source_id": source_id,
        "canonical_url": url,
        "final_url": fetch_result.get("final_url", url),
        "source_type": source_type,
        "content_hash": content_hash,
        "content_type": content_type,
        "http_status": http_status,
        "raw_path": str(raw_path.relative_to(output_dir)),
        "extracted_text": normalized_text[:10000],  # Store first 10k chars in JSON
        "extracted_text_path": None,  # Full text stored separately if needed
        "text_length": len(normalized_text),
        "retrieved_at": datetime.now().isoformat(),
        "version": 1  # Will be incremented if hash changes
    }
    
    # Save full extracted text if large
    if len(normalized_text) > 10000:
        text_path = output_dir / "extracted" / f"{source_id}_{content_hash[:8]}.txt"
        text_path.parent.mkdir(parents=True, exist_ok=True)
        text_path.write_text(normalized_text, encoding='utf-8')
        document["extracted_text_path"] = str(text_path.relative_to(output_dir))
    
    # Save document record
    doc_path = output_dir / "documents" / f"{source_id}_{content_hash[:8]}.json"
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    with open(doc_path, 'w', encoding='utf-8') as f:
        json.dump(document, f, indent=2, ensure_ascii=False)
    
    print(f"    [OK] Extracted {len(normalized_text)} chars, hash: {content_hash[:8]}")
    
    return document


def main():
    ensure_utf8_output()
    parser = argparse.ArgumentParser(description="Ingest approved sources")
    parser.add_argument("--sources", required=True, help="Path to sources_selected.json")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between fetches (seconds)")
    parser.add_argument("--max-sources", type=int, help="Max sources to process (for testing)")
    
    args = parser.parse_args()
    
    sources_path = Path(args.sources)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if not sources_path.exists():
        print(f"Error: Sources file not found: {sources_path}", file=sys.stderr)
        sys.exit(1)
    
    # Load sources
    with open(sources_path, 'r', encoding='utf-8') as f:
        sources_data = json.load(f)
    
    # Handle both formats: sources_selected (from score_sources.py) or validated_sources (from validate_source_relevance.py)
    sources = sources_data.get("sources_selected", sources_data.get("validated_sources", []))
    
    # If using validated_sources, filter to only approved sources (is_relevant: true)
    if "validated_sources" in sources_data:
        sources = [
            s for s in sources 
            if s.get("relevance_validation", {}).get("is_relevant", False) == True
        ]
        print(f"[INFO] Filtered to {len(sources)} approved sources from {len(sources_data.get('validated_sources', []))} validated")
    
    # Filter to specific element if requested
    if args.element:
        sources = [s for s in sources if s.get("element_id") == args.element]
        if not sources:
            print(f"Error: No sources found for element {args.element}", file=sys.stderr)
            sys.exit(1)
    
    # Limit for testing
    if args.max_sources:
        sources = sources[:args.max_sources]
    
    print(f"Ingesting {len(sources)} sources...")
    print(f"Output directory: {output_dir}\n")
    
    # Create a session for cookie persistence (helps with some sites)
    session = requests.Session()
    
    # Initialize browser only when needed (avoid overhead for direct PDFs)
    browser = None
    playwright = None
    def should_use_browser(source_list: List[Dict]) -> bool:
        for source in source_list:
            url = (source.get("url") or "").lower()
            domain = urlparse(url).netloc.lower()
            if domain in BOT_PROTECTED_DOMAINS:
                return True
        return False

    if HAS_PLAYWRIGHT and should_use_browser(sources):
        try:
            print("Initializing Chrome browser for bot-protected sites...")
            playwright = sync_playwright().start()
            browser = playwright.chromium.launch(
                headless=True,
                args=['--disable-blink-features=AutomationControlled']
            )
            print("Browser ready\n")
        except Exception as e:
            print(f"Warning: Could not start browser: {e}", file=sys.stderr)
            print("Will use requests only (may fail on bot-protected sites)\n", file=sys.stderr)
    
    documents = []
    failed = []
    
    try:
        for i, source in enumerate(sources, 1):
            element_id = source.get("element_id", "unknown")
            url = source.get("url", "")
            
            print(f"[{i}/{len(sources)}] Element {element_id}: {url[:60]}...")
            
            try:
                document = ingest_source(source, output_dir, args.course, session=session, browser=browser)
                if document:
                    documents.append(document)
                else:
                    failed.append({"source": source, "reason": "fetch_failed"})
            except Exception as e:
                print(f"  ERROR: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                failed.append({"source": source, "reason": str(e)})
            
            # Rate limiting with variable delay (appears more natural)
            if i < len(sources):
                # Add small random variation to delay (0.8x to 1.2x)
                import random
                actual_delay = args.delay * random.uniform(0.8, 1.2)
                time.sleep(actual_delay)
    finally:
        session.close()
        if browser:
            browser.close()
        if playwright:
            playwright.stop()
    
    # Save summary
    summary = {
        "course": args.course,
        "ingested_at": datetime.now().isoformat(),
        "total_sources": len(sources),
        "successful": len(documents),
        "failed": len(failed),
        "documents": documents,
        "failed_sources": failed
    }
    
    summary_path = output_dir / "ingestion_summary.json"
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    
    print(f"\n[OK] Ingested {len(documents)} sources successfully")
    print(f"[FAILED] Failed: {len(failed)} sources")
    print(f"[OK] Summary saved to: {summary_path}")


if __name__ == "__main__":
    main()
