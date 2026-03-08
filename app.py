import streamlit as st
import asyncio
import sys
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
import pandas as pd
from scraper.engine import scrape_google_maps
import io

st.set_page_config(page_title="Google Maps Scraper", layout="wide")

st.title("🗺️ Google Maps Scraper")
st.markdown("Extract business data directly from Google Maps using Playwright.")

st.subheader("Input")

keywords_raw = st.text_area("🔍 Search term(s) — one per line", "Coffee Shops", height=100, help="Enter one search term per line. E.g.:\nCoffee Shops\nRestaurants\nHotels")
location = st.text_input("📍 Location (use only one location per run)", "New York", help="E.g., New York, London")

col1, col2 = st.columns(2)
with col1:
    max_results = st.number_input("🎯 Number of places to extract (per each search term)", min_value=1, max_value=500, value=10)
with col2:
    language = st.selectbox("🌐 Language", options=["English", "Türkçe", "Español", "Français", "Deutsch"], index=1)

st.markdown("---")

with st.expander("🔍 Add-on: Search filters & categories"):
    filter_status = st.selectbox("Status", ["ANY", "OPEN", "CLOSED"], index=0, disabled=True, help="Filtering by specific status requires complex parsing, currently disabled.")
    filter_category = st.text_input("Category (leave empty for ANY)", help="Extract only places that contain this category string.")
    filter_price = st.selectbox("Price range", ["ANY", "$", "$$", "$$$", "$$$$"], index=0, disabled=True, help="Price parsing is not fully implemented.")
    filter_rating = st.selectbox("Minimum rating", ["ANY", "3", "4", "4.5"], index=0)

with st.expander("📌 Add-on: Additional place details scraping"):
    st.checkbox("Scrape Core Data (Name, Address, Phone, Website)", value=True, disabled=True)

with st.expander("🏢 Add-on: Company contacts enrichment"):
    addon_contact = st.checkbox("Extract social media links (Facebook, Instagram)", value=False)

with st.expander("⭐ Add-on: Reviews"):
    addon_reviews_enabled = st.checkbox("Scrape reviews and rating", value=False)
    if addon_reviews_enabled:
        addon_reviews_max = st.number_input("Maximum reviews to scrape", min_value=1, max_value=500, value=5)
        addon_reviews_sort = st.selectbox("Sort reviews by", ["Most relevant", "Newest", "Highest rating", "Lowest rating"])
    else:
        addon_reviews_max = 5
        addon_reviews_sort = "Most relevant"

with st.expander("🖼️ Add-on: Images"):
    addon_images_enabled = st.checkbox("Extract image URLs", value=False)
    if addon_images_enabled:
        addon_images_max = st.number_input("Maximum images to scrape per place", min_value=1, max_value=100, value=3)
    else:
        addon_images_max = 3

with st.expander("⚙️ Run options"):
    headless = st.checkbox("Headless Mode (Hide Browser)", value=True)
    concurrency = st.slider("🚀 Parallel tabs (concurrency)", min_value=1, max_value=5, value=3, help="Number of place pages to scrape simultaneously. Higher = faster but uses more RAM.")

st.markdown("<br>", unsafe_allow_html=True)
start_btn = st.button("▶️ Save & Start", type="primary")

if start_btn:
    # Parse keywords (one per line, strip empty lines)
    keywords = [k.strip() for k in keywords_raw.strip().split('\n') if k.strip()]
    
    if not keywords or not location:
        st.error("Please provide at least one Search Term and a Location.")
    else:
        # Prepare Add-ons dict
        addons = {
            'reviews': addon_reviews_enabled,
            'reviews_max': addon_reviews_max,
            'reviews_sort': addon_reviews_sort,
            'images': addon_images_enabled,
            'images_max': addon_images_max,
            'contact': addon_contact,
            'filter_category': filter_category,
            'filter_rating': filter_rating
        }
        
        # Map UI language to Google hl code
        lang_map = {"English": "en", "Türkçe": "tr", "Español": "es", "Français": "fr", "Deutsch": "de"}
        hl_code = lang_map.get(language, "tr")
        
        all_results = []
        total_keywords = len(keywords)
        
        progress_text = st.empty()
        progress_bar = st.progress(0)
        table_placeholder = st.empty()
        
        for kw_idx, keyword in enumerate(keywords):
            st.info(f"🔍 [{kw_idx+1}/{total_keywords}] Scraping '{keyword}' in '{location}'...")
            
            def update_progress(stats, current_data):
                # Progress accounts for keyword index + per-keyword progress
                kw_base = kw_idx / total_keywords
                kw_progress = stats['total'] / max(stats['max'], 1) / total_keywords
                pct = min(kw_base + kw_progress, 1.0)
                progress_bar.progress(pct)
                progress_text.text(f"[{kw_idx+1}/{total_keywords}] '{keyword}': {stats['total']}/{stats['max']} places. Latest: {stats['latest']}")
                
                if all_results or current_data:
                    combined = all_results + (current_data or [])
                    df = pd.DataFrame(combined)
                    table_placeholder.dataframe(df, width='stretch')
            
            with st.spinner(f"Scraping '{keyword}'..."):
                try:
                    results = asyncio.run(scrape_google_maps(
                        keyword=keyword,
                        location=location,
                        max_results=int(max_results),
                        headless=headless,
                        addons=addons,
                        progress_callback=update_progress,
                        language=hl_code,
                        concurrency=concurrency
                    ))
                    
                    # Add a "Search Term" column to track which keyword produced each result
                    for r in results:
                        r["Search Term"] = keyword
                    
                    all_results.extend(results)
                except Exception as e:
                    st.error(f"Error scraping '{keyword}': {e}")
        
        progress_bar.progress(1.0)
        progress_text.success(f"✅ Done! Scraped {len(all_results)} total records from {total_keywords} search term(s).")
        
        if all_results:
            final_df = pd.DataFrame(all_results)
            table_placeholder.dataframe(final_df, width='stretch')
            
            col1, col2 = st.columns(2)
            with col1:
                csv = final_df.to_csv(index=False).encode('utf-8')
                st.download_button("Download CSV", data=csv, file_name="scraped_data.csv", mime="text/csv", width='stretch')
            with col2:
                buffer = io.BytesIO()
                with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                    final_df.to_excel(writer, index=False, sheet_name='Data')
                st.download_button("Download Excel", data=buffer.getvalue(), file_name="scraped_data.xlsx", mime="application/vnd.ms-excel", width='stretch')
        else:
            st.warning("No results found. (Try adjusting your search terms or running without Headless to debug)")

