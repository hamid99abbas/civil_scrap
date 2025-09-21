"""
NY Courts WebCivil Scraper - Streamlit Frontend
This version provides a web interface where users can upload Excel files,
and only reCAPTCHA solving is manual while everything else is automated.
"""
import time
import logging
import pandas as pd
import random
import re
import io
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
import streamlit as st
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

# CONFIG
BASE_URL = "https://iapps.courts.state.ny.us/webcivilLocal/LCMain"
HEADLESS = False  # Must be False for manual reCAPTCHA solving

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

OUTPUT_COLS = [
    "IndexNumber", "AppearanceDate", "FirstPlaintiffFirm", "CaseName", "Time", "Purpose",
    "OutcomeType", "Judge", "Part", "Classification", "FilingDate", "DispositionDate",
    "AppearanceDate_1", "Time_1", "Purpose_1", "OutcomeType_1", "Judge_1", "Part_1",
    "MotSeq_1", "AppearanceDate_2", "Time_2", "Purpose_2", "OutcomeType_2", "Judge_2", "Part_2"
]


class StreamlitScraper:
    def __init__(self):
        self.driver = None
        self.results = []

    def init_driver(self):
        """Initialize Chrome driver with stealth settings"""
        if 'driver' not in st.session_state or st.session_state.driver is None:
            chrome_options = webdriver.ChromeOptions()

            # Add realistic user agent and settings
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument(
                "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--no-sandbox")

            try:
                self.driver = webdriver.Chrome(
                    service=ChromeService(ChromeDriverManager().install()),
                    options=chrome_options
                )

                # Execute anti-detection scripts
                self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                self.driver.execute_cdp_cmd('Network.setUserAgentOverride', {
                    "userAgent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                })

                self.driver.set_page_load_timeout(30)
                self.driver.implicitly_wait(3)

                st.session_state.driver = self.driver
                return True
            except Exception as e:
                st.error(f"Failed to initialize browser: {e}")
                return False
        else:
            self.driver = st.session_state.driver
            return True

    def navigate_to_search(self):
        """Navigate to the index search page"""
        try:
            self.driver.get(BASE_URL)
            time.sleep(2)

            # Look for index search link/button
            search_selectors = [
                "a[href*='search']",
                "a[href*='index']",
                "input[value*='Index']",
                "button:contains('Index')",
                "a:contains('Index Search')",
                "a:contains('Search')"
            ]

            for selector in search_selectors:
                try:
                    if "contains" in selector:
                        # Use XPath for text content
                        xpath = f"//*[contains(text(), '{selector.split(':contains(')[1][2:-3]}')]"
                        element = self.driver.find_element(By.XPATH, xpath)
                    else:
                        element = self.driver.find_element(By.CSS_SELECTOR, selector)

                    element.click()
                    time.sleep(2)
                    return True
                except:
                    continue

            return True  # Assume we're already on the right page
        except Exception as e:
            logger.error(f"Navigation error: {e}")
            return False

    def search_index_number(self, index_number):
        """Search for a specific index number"""
        try:
            # Find the index number input field
            input_selectors = [
                "input[name*='index']",
                "input[id*='index']",
                "input[type='text']",
                "input[placeholder*='index']"
            ]

            input_field = None
            for selector in input_selectors:
                try:
                    input_field = self.driver.find_element(By.CSS_SELECTOR, selector)
                    break
                except:
                    continue

            if not input_field:
                # Try to find any text input
                inputs = self.driver.find_elements(By.TAG_NAME, "input")
                for inp in inputs:
                    if inp.get_attribute("type") in ["text", None]:
                        input_field = inp
                        break

            if not input_field:
                return False, "Could not find index number input field"

            # Clear and enter the index number
            input_field.clear()
            input_field.send_keys(index_number)
            time.sleep(1)

            # Find and click search button
            search_selectors = [
                "input[type='submit']",
                "button[type='submit']",
                "input[value*='Find']",
                "input[value*='Search']",
                "button:contains('Find')",
                "button:contains('Search')"
            ]

            for selector in search_selectors:
                try:
                    if "contains" in selector:
                        xpath = f"//*[contains(text(), '{selector.split(':contains(')[1][2:-3]}')]"
                        element = self.driver.find_element(By.XPATH, xpath)
                    else:
                        element = self.driver.find_element(By.CSS_SELECTOR, selector)

                    element.click()
                    break
                except:
                    continue
            else:
                # Try pressing Enter
                input_field.send_keys(Keys.RETURN)

            return True, "Search initiated"

        except Exception as e:
            return False, str(e)

    def wait_for_captcha_or_results(self):
        """Wait for either CAPTCHA or search results"""
        try:
            # Check for CAPTCHA
            captcha_selectors = [
                "iframe[src*='recaptcha']",
                ".g-recaptcha",
                "#recaptcha",
                "[class*='captcha']",
                "[id*='captcha']"
            ]

            for selector in captcha_selectors:
                try:
                    captcha = self.driver.find_element(By.CSS_SELECTOR, selector)
                    if captcha.is_displayed():
                        return "captcha", "CAPTCHA detected"
                except:
                    continue

            # Wait for results
            time.sleep(3)

            # Check if we have results
            if self.has_search_results():
                return "results", "Results found"

            # Check for error messages
            error_indicators = ["no results", "not found", "error", "invalid"]
            page_text = self.driver.find_element(By.TAG_NAME, "body").text.lower()

            for indicator in error_indicators:
                if indicator in page_text:
                    return "error", f"Search error: {indicator}"

            return "unknown", "Unknown state"

        except Exception as e:
            return "error", str(e)

    def has_search_results(self):
        """Check if search results are present"""
        try:
            # Look for common result indicators
            result_indicators = [
                "table",
                ".result",
                "[class*='case']",
                "td",
                "tr"
            ]

            for selector in result_indicators:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                if len(elements) > 5:  # Arbitrary threshold
                    return True

            return False
        except:
            return False

    def scrape_page_data(self, index_number):
        """Extract data from current page"""
        result = dict.fromkeys(OUTPUT_COLS, None)
        result["IndexNumber"] = index_number

        try:
            time.sleep(2)  # Wait for page to fully load

            # Strategy 1: Extract from tables
            tables = self.driver.find_elements(By.TAG_NAME, "table")
            for table in tables:
                try:
                    self.extract_table_data(table, result)
                except:
                    continue

            # Strategy 2: Extract from page text patterns
            try:
                page_text = self.driver.find_element(By.TAG_NAME, "body").text
                self.extract_text_patterns(page_text, result)
            except:
                pass

            # Strategy 3: Extract from form elements
            try:
                self.extract_form_data(result)
            except:
                pass

            return result

        except Exception as e:
            logger.error(f"Error extracting data for {index_number}: {e}")
            return result

    def extract_table_data(self, table, result):
        """Extract data from HTML tables"""
        rows = table.find_elements(By.TAG_NAME, "tr")

        for row in rows:
            cells = row.find_elements(By.TAG_NAME, "td")
            if len(cells) < 2:
                continue

            for cell in cells:
                try:
                    text = cell.text.strip()
                    if not text:
                        continue

                    # Check for links
                    links = cell.find_elements(By.TAG_NAME, "a")
                    if links:
                        link_text = links[0].text.strip()
                        if link_text:
                            text = link_text

                    # Pattern matching
                    self.match_patterns(text, result)

                except:
                    continue

    def extract_text_patterns(self, page_text, result):
        """Extract data using regex patterns"""
        patterns = {
            "Classification": [r"Classification[:\s]+([^\n]+)", r"Case Type[:\s]+([^\n]+)"],
            "FilingDate": [r"Filing Date[:\s]+([^\n]+)", r"Filed[:\s]+([^\n]+)"],
            "DispositionDate": [r"Disposition[:\s]+([^\n]+)", r"Disposed[:\s]+([^\n]+)"],
            "CaseName": [r"Case Name[:\s]+([^\n]+)", r"Caption[:\s]+([^\n]+)"],
            "Judge": [r"Judge[:\s]+([^\n]+)", r"Hon\.[:\s]+([^\n]+)"],
            "Part": [r"Part[:\s]+([^\n]+)", r"Room[:\s]+([^\n]+)"],
        }

        for field, field_patterns in patterns.items():
            if result[field]:
                continue

            for pattern in field_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    result[field] = match.group(1).strip()
                    break

    def extract_form_data(self, result):
        """Extract data from form elements"""
        field_mappings = {
            "CaseName": ["caseName", "case-name", "caption"],
            "Judge": ["judge", "hon", "honorable"],
            "Part": ["part", "room", "courtroom"],
            "Classification": ["classification", "case-type", "type"],
        }

        for field, selectors in field_mappings.items():
            if result[field]:
                continue

            for selector in selectors:
                try:
                    element = self.driver.find_element(By.ID, selector)
                    text = element.text.strip() or element.get_attribute('value')
                    if text:
                        result[field] = text
                        break
                except:
                    try:
                        element = self.driver.find_element(By.CLASS_NAME, selector)
                        text = element.text.strip()
                        if text:
                            result[field] = text
                            break
                    except:
                        continue

    def match_patterns(self, text, result):
        """Match text against known patterns"""
        if self.is_date_pattern(text):
            if not result["AppearanceDate"]:
                result["AppearanceDate"] = text
            elif not result["FilingDate"]:
                result["FilingDate"] = text
        elif self.is_judge_pattern(text):
            if not result["Judge"]:
                result["Judge"] = text
        elif self.is_firm_pattern(text):
            if not result["FirstPlaintiffFirm"]:
                result["FirstPlaintiffFirm"] = text
        elif self.is_time_pattern(text):
            if not result["Time"]:
                result["Time"] = text

    def is_date_pattern(self, text):
        """Check if text looks like a date"""
        date_patterns = [
            r'\d{1,2}/\d{1,2}/\d{2,4}',
            r'\d{1,2}-\d{1,2}-\d{2,4}',
            r'\d{4}-\d{1,2}-\d{1,2}'
        ]
        return any(re.match(pattern, text) for pattern in date_patterns)

    def is_judge_pattern(self, text):
        """Check if text looks like a judge name"""
        return "hon." in text.lower() or "judge" in text.lower()

    def is_firm_pattern(self, text):
        """Check if text looks like a law firm"""
        firm_indicators = ["law", "attorney", "esq", "llc", "pllc", "pc", "&"]
        return any(indicator in text.lower() for indicator in firm_indicators)

    def is_time_pattern(self, text):
        """Check if text looks like a time"""
        return bool(re.match(r'\d{1,2}:\d{2}', text))

    def cleanup(self):
        """Cleanup browser resources"""
        try:
            if self.driver:
                self.driver.quit()
            if 'driver' in st.session_state:
                st.session_state.driver = None
        except:
            pass


def main():
    st.set_page_config(
        page_title="NY Courts Scraper",
        page_icon="⚖️",
        layout="wide"
    )

    st.title("⚖️ NY Courts WebCivil Scraper")
    st.markdown("Upload your Excel file with index numbers and scrape court data automatically!")

    # Initialize session state
    if 'scraper' not in st.session_state:
        st.session_state.scraper = StreamlitScraper()
    if 'scraping_status' not in st.session_state:
        st.session_state.scraping_status = 'idle'
    if 'results' not in st.session_state:
        st.session_state.results = []
    if 'current_index' not in st.session_state:
        st.session_state.current_index = 0

    # Sidebar for file upload and controls
    with st.sidebar:
        st.header("📁 File Upload")

        uploaded_file = st.file_uploader(
            "Choose Excel file",
            type=['xlsx', 'xls'],
            help="Upload an Excel file containing index numbers"
        )

        if uploaded_file is not None:
            try:
                # Read the Excel file
                df = pd.read_excel(uploaded_file)
                st.success(f"✅ File loaded: {len(df)} rows")

                # Let user select the column with index numbers
                st.subheader("📋 Column Selection")
                possible_cols = ["IndexNumber", "Index #:", "Index Number", "Index", "Case Number"]

                # Try to auto-detect the column
                detected_col = None
                for col in possible_cols:
                    if col in df.columns:
                        detected_col = col
                        break

                if not detected_col and len(df.columns) > 0:
                    detected_col = df.columns[0]

                selected_col = st.selectbox(
                    "Select Index Number Column:",
                    df.columns,
                    index=df.columns.get_loc(detected_col) if detected_col else 0
                )

                # Extract index numbers
                index_numbers = df[selected_col].dropna().astype(str).str.strip().tolist()
                st.info(f"📊 Found {len(index_numbers)} index numbers")

                # Show preview
                with st.expander("🔍 Preview Index Numbers"):
                    st.write(index_numbers[:10])
                    if len(index_numbers) > 10:
                        st.write(f"... and {len(index_numbers) - 10} more")

                # Store in session state
                st.session_state.index_numbers = index_numbers

            except Exception as e:
                st.error(f"❌ Error reading file: {e}")

    # Main content area
    col1, col2 = st.columns([2, 1])

    with col1:
        st.header("🚀 Scraping Control")

        if 'index_numbers' not in st.session_state:
            st.info("👆 Please upload an Excel file to get started")
        else:
            # Start scraping button
            if st.session_state.scraping_status == 'idle':
                if st.button("🎯 Start Scraping", type="primary"):
                    if st.session_state.scraper.init_driver():
                        st.session_state.scraping_status = 'running'
                        st.session_state.current_index = 0
                        st.session_state.results = []
                        st.rerun()

            # Show scraping progress
            elif st.session_state.scraping_status == 'running':
                st.subheader("📈 Scraping Progress")

                progress = st.session_state.current_index / len(st.session_state.index_numbers)
                st.progress(progress)

                current_number = st.session_state.index_numbers[st.session_state.current_index]
                st.info(
                    f"🔍 Currently processing: **{current_number}** ({st.session_state.current_index + 1}/{len(st.session_state.index_numbers)})")

                # Automatic processing
                if st.session_state.current_index < len(st.session_state.index_numbers):
                    process_current_index()
                else:
                    # Scraping completed
                    st.session_state.scraping_status = 'completed'
                    st.rerun()

            elif st.session_state.scraping_status == 'completed':
                st.success("🎉 Scraping completed!")
                show_results()

            elif st.session_state.scraping_status == 'captcha':
                st.warning("🤖 CAPTCHA detected! Please solve it manually in the browser window, then click 'Continue'")

                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button("✅ Continue After CAPTCHA"):
                        st.session_state.scraping_status = 'running'
                        st.rerun()

                with col_b:
                    if st.button("⏭️ Skip Current"):
                        skip_current_index()
                        st.rerun()

    with col2:
        st.header("📊 Status")

        if st.session_state.scraping_status == 'idle':
            st.info("⏳ Ready to start")
        elif st.session_state.scraping_status == 'running':
            st.success("🔄 Scraping in progress...")
        elif st.session_state.scraping_status == 'captcha':
            st.warning("🤖 Waiting for CAPTCHA")
        elif st.session_state.scraping_status == 'completed':
            st.success("✅ Completed")

        # Results summary
        if st.session_state.results:
            st.subheader("📈 Results Summary")
            st.metric("Records Scraped", len(st.session_state.results))

            # Quick access to results if we have data
            if len(st.session_state.results) > 0:
                if st.button("📥 View Results", type="primary"):
                    st.session_state.scraping_status = 'completed'
                    st.rerun()

        # Emergency stop button
        if st.session_state.scraping_status in ['running', 'captcha']:
            if st.button("🛑 Stop Scraping", type="secondary"):
                st.session_state.scraper.cleanup()
                st.session_state.scraping_status = 'completed'  # Changed to 'completed' to show results
                st.rerun()


def process_current_index():
    """Process the current index number"""
    try:
        current_number = st.session_state.index_numbers[st.session_state.current_index]
        scraper = st.session_state.scraper

        # Navigate to search if needed
        if st.session_state.current_index == 0:
            if not scraper.navigate_to_search():
                st.error("❌ Failed to navigate to search page")
                return

        # Search for the index number
        success, message = scraper.search_index_number(current_number)
        if not success:
            st.error(f"❌ Search failed: {message}")
            skip_current_index()
            return

        # Wait for results or CAPTCHA
        time.sleep(2)
        status, message = scraper.wait_for_captcha_or_results()

        if status == "captcha":
            st.session_state.scraping_status = 'captcha'
            return
        elif status == "results":
            # Extract data
            result = scraper.scrape_page_data(current_number)
            st.session_state.results.append(result)

            # Move to next
            st.session_state.current_index += 1
            time.sleep(random.uniform(1, 3))  # Random delay

        elif status == "error":
            st.warning(f"⚠️ {message} for {current_number}")
            # Add empty result
            empty_result = dict.fromkeys(OUTPUT_COLS, None)
            empty_result["IndexNumber"] = current_number
            st.session_state.results.append(empty_result)
            st.session_state.current_index += 1

        # Continue processing
        if st.session_state.current_index < len(st.session_state.index_numbers):
            time.sleep(1)
            st.rerun()
        else:
            st.session_state.scraping_status = 'completed'
            st.rerun()

    except Exception as e:
        st.error(f"❌ Processing error: {e}")
        skip_current_index()


def skip_current_index():
    """Skip the current index and move to next"""
    current_number = st.session_state.index_numbers[st.session_state.current_index]

    # Add empty result
    empty_result = dict.fromkeys(OUTPUT_COLS, None)
    empty_result["IndexNumber"] = current_number
    st.session_state.results.append(empty_result)

    # Move to next
    st.session_state.current_index += 1
    if st.session_state.current_index >= len(st.session_state.index_numbers):
        st.session_state.scraping_status = 'completed'
    else:
        st.session_state.scraping_status = 'running'


def show_results():
    """Display and download results"""
    st.header("📥 Download Results")

    if st.session_state.results:
        # Create DataFrame
        df_results = pd.DataFrame(st.session_state.results)

        # Show preview
        st.subheader("🔍 Results Preview")
        st.dataframe(df_results.head(10))

        # Download button
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df_results.to_excel(writer, sheet_name='Scraped Data', index=False)

        st.download_button(
            label="📥 Download Results (Excel)",
            data=output.getvalue(),
            file_name=f"ny_courts_results_{int(time.time())}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        # Reset button
        if st.button("🔄 Start New Scraping"):
            st.session_state.scraper.cleanup()
            st.session_state.scraping_status = 'idle'
            st.session_state.results = []
            st.session_state.current_index = 0
            st.rerun()
    else:
        st.info("No results to display")


if __name__ == "__main__":
    main()