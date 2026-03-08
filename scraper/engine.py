import asyncio
from playwright.async_api import async_playwright, Page, Route
import pandas as pd
import logging
import urllib.parse
import re
from .enrichment import enrich_contact_info

logger = logging.getLogger(__name__)

def make_block_resources(allow_images=False):
    """Factory to create a resource blocker with optional image allowance."""
    blocked = ["media", "font"]
    if not allow_images:
        blocked.append("image")
    
    async def block_resources(route: Route):
        if route.request.resource_type in blocked:
            await route.abort()
        else:
            await route.continue_()
    return block_resources

async def get_element_text(locator, timeout=2000):
    try:
        return await locator.inner_text(timeout=timeout)
    except Exception:
        return ""

async def get_element_attribute(locator, attr, timeout=2000):
    try:
        return await locator.get_attribute(attr, timeout=timeout)
    except Exception:
        return ""

async def scrape_place_details(context, href, addons, apply_stealth, reviews_sort='Most relevant'):
    """Scrape a single place's details. Runs concurrently in a pool."""
    new_page = await context.new_page()
    if apply_stealth:
        await apply_stealth(new_page)
    allow_images = addons.get('images', False)
    await new_page.route("**/*", make_block_resources(allow_images=allow_images))
    
    try:
        await new_page.goto(href, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)
        
        # Core Data Extraction
        name = await get_element_text(new_page.locator("h1.DUwDvf"))
        address = await get_element_text(new_page.locator("button[data-item-id='address']"))
        phone = await get_element_text(new_page.locator("button[data-tooltip*='phone']").first)
        website = await get_element_attribute(new_page.locator("a[data-item-id='authority']").first, "href")
        category = await get_element_text(new_page.locator("button[jsaction='pane.rating.category']").first)
        rating = await get_element_text(new_page.locator("div.F7nice > span").first)
        
        data = {
            "Name": name,
            "Address": address,
            "Phone": phone,
            "Website": website,
            "Category": category,
            "Rating": rating,
            "Google Maps URL": href
        }
        
        # Add-ons: Reviews
        if addons.get('reviews', False):
            reviews_max = addons.get('reviews_max', 5)
            all_reviews = []
            
            # Step 1: Click the Reviews/Yorumlar tab
            tab_clicked = False
            try:
                for tab_sel in ["[role='tab']:has-text('Yorumlar')", "[role='tab']:has-text('Reviews')"]:
                    tab_loc = new_page.locator(tab_sel).first
                    if await tab_loc.count() > 0:
                        await tab_loc.click(force=True)
                        tab_clicked = True
                        await asyncio.sleep(3)
                        break
            except Exception as tab_e:
                logger.warning(f"Failed to click reviews tab: {tab_e}")
            
            # Step 2: Scroll to load reviews
            load_target = max(reviews_max * 3, 20)
            if tab_clicked:
                try:
                    scrollable = new_page.locator("div.m6QErb.DxyBCb.kA9KIf.dS8AEf").first
                    if await scrollable.count() == 0:
                        scrollable = new_page.locator("div.m6QErb:has(div.jftiEf)").first
                    
                    if await scrollable.count() > 0:
                        scroll_attempts = 0
                        max_scroll = (load_target // 5) + 5
                        while scroll_attempts < max_scroll:
                            current_count = await new_page.locator("div.jftiEf").count()
                            if current_count >= load_target:
                                break
                            await scrollable.evaluate("(node) => node.scrollTop = node.scrollHeight")
                            await asyncio.sleep(1.5)
                            scroll_attempts += 1
                except Exception as scroll_e:
                    logger.warning(f"Failed to scroll reviews: {scroll_e}")
            
            # Step 3: Extract ALL reviews
            try:
                expand_btns = await new_page.locator("button.w8nwRe").all()
                for btn in expand_btns:
                    try:
                        await btn.click(force=True)
                    except:
                        pass
                
                review_blocks = await new_page.locator("div.jftiEf").all()
                for block in review_blocks:
                    author = await get_element_text(block.locator("div.d4r55"))
                    text = await get_element_text(block.locator("span.wiI7pd"))
                    
                    star_int = 0
                    try:
                        stars_elem = block.locator("span.kvMYJc").first
                        if await stars_elem.count() > 0:
                            aria_label = await stars_elem.get_attribute("aria-label")
                            if aria_label:
                                match = re.search(r'(\d+)', aria_label)
                                if match:
                                    star_int = int(match.group(1))
                    except:
                        pass
                    
                    if text:
                        all_reviews.append((star_int, author, text))
            except Exception as extract_e:
                logger.warning(f"Failed to extract review details: {extract_e}")
            
            # Step 4: Sort reviews in Python
            if reviews_sort == "Lowest rating":
                all_reviews.sort(key=lambda r: r[0])
            elif reviews_sort == "Highest rating":
                all_reviews.sort(key=lambda r: r[0], reverse=True)
            
            selected = all_reviews[:reviews_max]
            extracted_reviews = [f"[{s}★] {a}: {t}" for s, a, t in selected]
            data["Reviews"] = " | ".join(extracted_reviews)
            
        if addons.get('images', False):
            images_max = addons.get('images_max', 3)
            img_urls = []
            try:
                # Method 1: Photo buttons with background-image style (button.Tya61d)
                photo_btns = await new_page.locator("button.Tya61d[style*='background-image']").all()
                for btn in photo_btns[:images_max]:
                    style = await btn.get_attribute("style")
                    if style:
                        url_match = re.search(r'url\("?([^"\)]+)"?\)', style)
                        if url_match:
                            img_urls.append(url_match.group(1))
                
                # Method 2: Fallback to img.DaSXdd src if method 1 found nothing
                if not img_urls:
                    photo_imgs = await new_page.locator("img.DaSXdd").all()
                    for img in photo_imgs[:images_max]:
                        src = await img.get_attribute("src")
                        if src and 'googleusercontent.com' in src:
                            img_urls.append(src)
            except Exception:
                pass
            data["Image URLs"] = ", ".join(img_urls[:images_max])
            
        if addons.get('contact', False) and website:
            contacts = await enrich_contact_info(website)
            data.update(contacts)
        
        return data, name
        
    except Exception as e:
        logger.error(f"Error scraping profile {href}: {e}")
        return None, ""
    finally:
        await new_page.close()


async def scrape_google_maps(keyword: str, location: str, max_results: int = 10, headless: bool = True, addons: dict = None, progress_callback = None, language: str = 'tr', concurrency: int = 3):
    if addons is None:
        addons = {}
        
    results = []
    reviews_sort = addons.get('reviews_sort', 'Most relevant')
    
    # Concurrency limiter
    semaphore = asyncio.Semaphore(concurrency)
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless, 
            args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-blink-features=AutomationControlled']
        )
        context = await browser.new_context(
            viewport={'width': 1280, 'height': 800},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            permissions=[] 
        )
        
        try:
            from playwright_stealth import Stealth
            stealth_instance = Stealth()
            apply_stealth = stealth_instance.apply_stealth_async
        except (ImportError, AttributeError):
            try:
                from playwright_stealth import stealth_async as apply_stealth
            except ImportError:
                apply_stealth = None
                logger.warning("playwright-stealth not found, running without stealth")
            
        page = await context.new_page()
        if apply_stealth:
            await apply_stealth(page)
            
        await page.route("**/*", make_block_resources(allow_images=False))
        
        search_query = f"{keyword} in {location}" if location else keyword
        encoded_query = urllib.parse.quote(search_query)
        url = f"https://www.google.com/maps/search/{encoded_query}?hl={language}"
        
        logger.info(f"Navigating to {url}")
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        
        # Accept cookies if the dialog appears
        try:
            buttons = await page.locator("button").all()
            for btn in buttons:
                text = await btn.inner_text()
                if text and 'Accept all' in text:
                    await btn.click()
                    break
        except Exception:
            pass

        await asyncio.sleep(3)
        
        scraped_links = set()
        
        # Custom filter functions
        f_cat = addons.get('filter_category', '').strip().lower()
        f_rate = addons.get('filter_rating', 'ANY')
        
        def passes_filters(data):
            if f_cat and f_cat not in data.get('Category', '').lower():
                return False
            if f_rate != 'ANY':
                try:
                    r_val = float(data.get('Rating', '0').replace(',', '.'))
                    if r_val < float(f_rate):
                        return False
                except ValueError:
                    return False
            return True
        
        while len(results) < max_results:
            feed_locator = page.locator('div[role="feed"]').first
            count = await feed_locator.count()
            
            links = await page.locator("a[href*='/maps/place/']").all()
            new_links_found = False
            
            # Collect new unique hrefs for this batch
            batch_hrefs = []
            for link in links:
                if len(results) + len(batch_hrefs) >= max_results + 5:  # slight over-collect for filters
                    break
                    
                href = await link.get_attribute('href')
                base_href = href.split('?')[0] if href else ''
                
                if base_href and base_href not in scraped_links:
                    scraped_links.add(base_href)
                    new_links_found = True
                    batch_hrefs.append(href)
            
            if batch_hrefs:
                # Scrape this batch concurrently with semaphore limiting
                async def scrape_with_limit(href):
                    async with semaphore:
                        return await scrape_place_details(context, href, addons, apply_stealth, reviews_sort)
                
                tasks = [scrape_with_limit(href) for href in batch_hrefs]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                for result in batch_results:
                    if isinstance(result, Exception):
                        logger.error(f"Batch task error: {result}")
                        continue
                    
                    data, name = result
                    if data is None:
                        continue
                    
                    if not passes_filters(data):
                        continue
                        
                    results.append(data)
                    
                    if progress_callback:
                        progress_callback({
                            "total": len(results),
                            "max": max_results,
                            "latest": name
                        }, results)
                    
                    if len(results) >= max_results:
                        break
            
            if len(results) >= max_results:
                break
                
            if not new_links_found:
                if count > 0:
                    try:
                        await feed_locator.hover()
                        await page.mouse.wheel(0, 3000)
                        await asyncio.sleep(2)
                    except Exception as e:
                        logger.error(f"Failed to scroll: {e}")
                        break
                else:
                    break

        await browser.close()
    return results[:max_results]
