import aiohttp
from bs4 import BeautifulSoup
import re
import logging

logger = logging.getLogger(__name__)

async def enrich_contact_info(url: str) -> dict:
    """
    Scrapes the given website URL for social media links (Facebook, Instagram).
    Returns a dictionary with the found links.
    """
    contacts = {
        "Facebook": "",
        "Instagram": "",
        "LinkedIn": "",
        "Twitter": "",
        "YouTube": "",
        "Emails": ""
    }
    
    if not url or not url.startswith('http'):
        return contacts
        
    try:
        timeout = aiohttp.ClientTimeout(total=5, connect=3)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, headers={'User-Agent': 'Mozilla/5.0'}, ssl=False) as response:
                if response.status == 200:
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Regex for emails
                    email_pattern = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
                    found_emails = set(re.findall(email_pattern, html))
                    # Filter out common false positives
                    valid_emails = [e for e in found_emails if not e.endswith(('png', 'jpg', 'jpeg', 'gif', 'css', 'js'))]
                    contacts['Emails'] = ", ".join(valid_emails)

                    # Find all links
                    for a_tag in soup.find_all('a', href=True):
                        href = a_tag['href'].lower()
                        if 'facebook.com' in href and not contacts['Facebook']:
                            contacts['Facebook'] = a_tag['href']
                        elif 'instagram.com' in href and not contacts['Instagram']:
                            contacts['Instagram'] = a_tag['href']
                        elif 'linkedin.com/company' in href and not contacts['LinkedIn']:
                            contacts['LinkedIn'] = a_tag['href']
                        elif 'twitter.com' in href or 'x.com' in href and not contacts['Twitter']:
                            contacts['Twitter'] = a_tag['href']
                        elif 'youtube.com' in href and not contacts['YouTube']:
                            contacts['YouTube'] = a_tag['href']
    except Exception as e:
        logger.warning(f"Failed to enrich contact info from {url}: {e}")
        
    return contacts
