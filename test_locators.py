import asyncio, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(viewport={'width': 1280, 'height': 800})
        page = await context.new_page()

        await page.goto("https://www.google.com/maps/search/Farcı+in+Bostancı?hl=tr")
        await asyncio.sleep(5)
        links = await page.locator("a[href*='/maps/place/']").all()
        href = await links[0].get_attribute('href')
        
        new_page = await context.new_page()
        await new_page.goto(href)
        await asyncio.sleep(4)

        # Try various image selectors
        print("=== Testing image selectors ===")
        selectors = [
            "button[aria-label*='Photo'] > div.U39Pmb",
            "button[aria-label*='photo'] > div.U39Pmb",
            "button[aria-label*='Fotoğraf'] > div.U39Pmb",
            "button[aria-label*='fotoğraf']",
            "button[aria-label*='foto']",
            "div.U39Pmb",
            "img.ofr1hc",
            "div[role='img']",
            "img[decoding='async']",
            "button.aoRNLd",
            "a[data-photo-index]",
        ]
        for sel in selectors:
            cnt = await new_page.locator(sel).count()
            if cnt > 0:
                print(f"  ✅ '{sel}' count={cnt}")
            else:
                print(f"  ❌ '{sel}' count=0")

        # Dump all elements with background-image style
        print("\n=== Elements with background-image ===")
        divs_with_bg = await new_page.locator("[style*='background-image']").all()
        print(f"Found {len(divs_with_bg)} elements with background-image")
        for i, d in enumerate(divs_with_bg[:5]):
            tag = await d.evaluate("el => el.tagName")
            cls = await d.get_attribute("class") or ""
            style = await d.get_attribute("style") or ""
            parent_aria = ""
            try:
                parent_aria = await d.evaluate("el => el.parentElement?.getAttribute('aria-label') || ''")
            except:
                pass
            print(f"  [{i}] <{tag}> class='{cls}' parent_aria='{parent_aria}' style='{style[:100]}'")

        # Try to find the photo carousel/gallery area
        print("\n=== Photo gallery buttons ===")
        photo_btns = await new_page.locator("button[jsaction*='photo']").all()
        print(f"Found {len(photo_btns)} photo-related buttons")
        
        # Check for img tags in the header area
        print("\n=== All img tags ===")
        imgs = await new_page.locator("img").all()
        for i, img in enumerate(imgs[:10]):
            src = await img.get_attribute("src") or ""
            alt = await img.get_attribute("alt") or ""
            cls = await img.get_attribute("class") or ""
            if src and 'google' in src:
                print(f"  [{i}] class='{cls}' alt='{alt}' src='{src[:100]}'")

        await asyncio.sleep(3)
        await browser.close()

asyncio.run(main())
