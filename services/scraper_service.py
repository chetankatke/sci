import asyncio
import logging
import random
import re
from datetime import datetime
from pathlib import Path
from typing import List, Callable, Optional, Dict
from urllib.parse import unquote

import aiohttp
from playwright.async_api import async_playwright, Page, expect
from playwright_stealth import Stealth

from models.judgment import Judgment
from services.ai_service import AIService

logger = logging.getLogger(__name__)

class ScraperService:
    def __init__(self, download_dir: Path, ai_service: AIService):
        self.download_dir = Path(download_dir)
        self.ai_service = ai_service
        self.url = "https://www.sci.gov.in/judgements-judgement-date/"
        self.max_retries = 5
        self.concurrent_downloads = 5
        self.captcha_filename = "captcha_temp.png"
        
        # Default configurations
        self.save_links = False
        self.download_files = True
        self.captcha_mode = "auto" # "auto" or "manual"
        
        # Future for manual captcha input
        self._manual_captcha_future: Optional[asyncio.Future] = None

    def set_manual_captcha_result(self, result: str):
        """Called by the UI to provide the solved CAPTCHA."""
        logger.info(f"📥 Received manual CAPTCHA result: {result}")
        if self._manual_captcha_future and not self._manual_captcha_future.done():
            # Ensure we resolve the future on the correct loop thread
            self._manual_captcha_future.get_loop().call_soon_threadsafe(
                self._manual_captcha_future.set_result, result
            )

    async def scrape_judgments(
        self, 
        start_date: str, 
        end_date: str, 
        progress_callback: Optional[Callable[[str], None]] = None,
        request_manual_captcha_callback: Optional[Callable[[str], None]] = None
    ) -> List[Judgment]:
        """
        Scrapes judgments for a given date range.
        Dates should be in DD-MM-YYYY format.
        """
        def log(msg: str):
            logger.info(msg)
            if progress_callback:
                progress_callback(msg)

        log(f"🚀 Starting scrape for range: {start_date} to {end_date}")
        
        judgments: List[Judgment] = []

        async with async_playwright() as p:
            # Akamai often blocks headless browsers. Using headful mode for better success.
            # We also disable the automation flag in blink.
            browser = await p.chromium.launch(
                headless=False,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-addressbar-autofill-prefix-check",
                ]
            )
            
            # Using a high-quality desktop User-Agent
            user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
            
            context = await browser.new_context(
                user_agent=user_agent,
                viewport={'width': 1280, 'height': 800},
                extra_http_headers={
                    "Accept-Language": "en-US,en;q=0.9",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
                    "DNT": "1",
                    "Connection": "keep-alive",
                    "Upgrade-Insecure-Requests": "1"
                }
            )
            
            # Apply stealth
            page = await context.new_page()
            await Stealth().apply_stealth_async(page)

            try:
                success = False
                for attempt in range(self.max_retries):
                    log(f"Attempt {attempt + 1}/{self.max_retries}...")
                    
                    try:
                        # 1. First visit the root domain to get cookies and look 'human'
                        log("🌍 Visiting root domain to establish session...")
                        await page.goto("https://www.sci.gov.in/", wait_until="domcontentloaded", timeout=60000)
                        await asyncio.sleep(random.uniform(3, 6))

                        # 2. Navigate to the specific judgements page
                        log(f"🔗 Navigating to judgements page: {self.url}")
                        await page.goto(self.url, wait_until="domcontentloaded", timeout=60000)
                        
                        # Wait for stability
                        await asyncio.sleep(random.uniform(4, 7))

                        if "Access Denied" in await page.title():
                            log("❌ Access Denied by security service (Akamai).")
                            # If blocked, try waiting longer or just retry
                            await asyncio.sleep(5)
                            continue

                        # Handle CAPTCHA
                        captcha_solved = await self._handle_captcha(page, log, request_manual_captcha_callback)
                        if not captcha_solved:
                            log("❌ CAPTCHA solving failed or skipped.")
                            continue

                        # Fill dates and submit
                        await page.locator("#from_date").fill(start_date)
                        await page.locator("#to_date").fill(end_date)
                        await page.locator("#siwp_captcha_value_0").fill(captcha_solved)
                        
                        await page.locator('input[type="submit"][name="submit"]').click()

                        # Wait for results
                        results = page.locator("#cnrResults table")
                        no_records = page.locator(".notfound:has-text('No records found')")
                        error_msg = page.locator(".notfound:has-text('incorrect'), font[color='red']")
                        
                        await expect(results.or_(no_records).or_(error_msg)).to_be_visible(timeout=30000)

                        if await error_msg.is_visible():
                            log(f"❌ Form error: {await error_msg.inner_text()}")
                            continue
                        elif await no_records.is_visible():
                            log("✅ No records found for this range.")
                            success = True
                            break
                        elif await results.is_visible():
                            log("✅ Results found. Parsing table...")
                            judgments = await self._parse_results_table(page, log)
                            success = True
                            break
                    
                    except Exception as e:
                        log(f"⚠️ Error during attempt {attempt + 1}: {str(e)}")
                        await asyncio.sleep(2)

                if success and judgments:
                    if self.save_links:
                        self._save_links_to_json(judgments, log)

                    if self.download_files:
                        log(f"🔍 Found {len(judgments)} judgments. Starting downloads...")
                        await self._download_pdfs(judgments, log)
                    else:
                        log("⚠️ Skipping PDF downloads per configuration.")
                    
                    log("🎉 Scrape complete.")
                elif not success:
                    log("❌ Failed to scrape judgments after max retries.")

            finally:
                await browser.close()
                captcha_path = Path(self.captcha_filename)
                if captcha_path.exists():
                    captcha_path.unlink()

        return judgments

    def _save_links_to_json(self, judgments: List[Judgment], log_func: Callable[[str], None]):
        """
        Saves judgment links to a JSON file in the corresponding year/month directory.
        """
        # Group judgments by year/month to save them in correct places
        grouped: Dict[str, List[Judgment]] = {}
        for j in judgments:
            try:
                dt = datetime.strptime(j.judgment_date, "%d-%m-%Y")
                date_str = dt.strftime("%d-%m-%Y")
                path_key = f"{dt.year}/{dt.strftime('%B')}/{date_str}"
            except:
                path_key = "unsorted"
            
            if path_key not in grouped:
                grouped[path_key] = []
            grouped[path_key].append(j)

        for path_key, group in grouped.items():
            target_dir = self.download_dir / path_key
            target_dir.mkdir(parents=True, exist_ok=True)
            links = [j.pdf_url for j in group]
            try:
                import json
                with open(target_dir / "links.json", 'w') as f:
                    json.dump(links, f, indent=4)
                log_func(f"📝 Saved {len(links)} links to {target_dir}/links.json")
            except Exception as e:
                log_func(f"⚠️ Failed to save links: {str(e)}")

    async def scrape_judgments_for_date(
        self, 
        date_str: str, 
        progress_callback: Optional[Callable[[str], None]] = None
    ) -> List[Judgment]:
        """
        Scrapes judgments for a single date.
        Date should be in DD-MM-YYYY format.
        """
        return await self.scrape_judgments(date_str, date_str, progress_callback)

    async def _handle_captcha(self, page: Page, log_func: Callable[[str], None], request_manual_callback: Optional[Callable[[str], None]]) -> Optional[str]:
        captcha_locator = page.locator("#siwp_captcha_image_0").or_(page.locator("img[id^='siwp_captcha_image']")).first
        try:
            await captcha_locator.evaluate("el => { el.style.display = 'block'; el.style.visibility = 'visible'; el.parentElement.style.display = 'block'; }")
            await expect(captcha_locator).to_be_visible(timeout=10000)
            
            captcha_path = Path(self.captcha_filename).absolute()
            await captcha_locator.screenshot(path=captcha_path)
            
            # Try AI first if mode is auto
            if self.captcha_mode == "auto":
                log_func("🤖 Attempting AI CAPTCHA solve...")
                try:
                    solution = await self.ai_service.solve_captcha(captcha_path)
                    if solution and solution.isdigit():
                        log_func(f"🤖 AI solved CAPTCHA: {solution}")
                        return solution
                    log_func("⚠️ AI failed to solve CAPTCHA accurately.")
                except Exception as e:
                    log_func(f"⚠️ AI CAPTCHA error: {str(e)}")

            # Fallback or manual mode
            if request_manual_callback:
                log_func("⌨️ Requesting manual CAPTCHA solve...")
                self._manual_captcha_future = asyncio.get_running_loop().create_future()
                try:
                    request_manual_callback(str(captcha_path))
                    result = await self._manual_captcha_future
                    log_func(f"✅ Manual CAPTCHA solution received: {result}")
                    return result
                except asyncio.CancelledError:
                    log_func("🛑 Manual CAPTCHA request cancelled.")
                    return None
                finally:
                    self._manual_captcha_future = None
            
            return None
        except Exception as e:
            log_func(f"❌ CAPTCHA handling error: {str(e)}")
            return None

    async def _parse_results_table(self, page: Page, log_func: Callable[[str], None]) -> List[Judgment]:
        rows = page.locator("#cnrResults table tr:has(td)")
        count = await rows.count()
        judgments = []

        for i in range(count):
            row = rows.nth(i)
            
            diary_no = await self._get_cell_text(row, "Diary No.")
            case_no = await self._get_cell_text(row, "Case No.")
            party = await self._get_cell_text(row, "Petitioner / Respondent")
            date_str = await self._get_cell_text(row, "Judgment Date")
            
            petitioner, respondent = self._split_party(party)
            
            pdf_link_el = row.locator('a[href$=".pdf"]').first
            pdf_url = ""
            if await pdf_link_el.count() > 0:
                pdf_url = await pdf_link_el.get_attribute("href") or ""

            judgment_cell_text = await self._get_cell_text(row, "Judgment")
            match = re.search(r'(\d+)\s+INSC\s+(\d+)', judgment_cell_text)
            citation = f"{match.group(1)}_INSC_{match.group(2)}" if match else None

            if pdf_url:
                judgments.append(Judgment(
                    diary_number=diary_no,
                    case_number=case_no,
                    petitioner=petitioner,
                    respondent=respondent,
                    judgment_date=date_str,
                    pdf_url=pdf_url,
                    neutral_citation=citation
                ))

        return judgments

    async def _get_cell_text(self, row, data_th: str) -> str:
        cell = row.locator(f'td[data-th="{data_th}"]')
        if await cell.count() > 0:
            return (await cell.inner_text()).strip()
        return ""

    def _split_party(self, party_text: str) -> (str, str):
        if "Vs." in party_text:
            parts = party_text.split("Vs.", 1)
            return parts[0].strip(), parts[1].strip()
        elif "VS" in party_text:
            parts = party_text.split("VS", 1)
            return parts[0].strip(), parts[1].strip()
        return party_text.strip(), ""

    async def _download_pdfs(self, judgments: List[Judgment], log_func: Callable[[str], None]):
        semaphore = asyncio.Semaphore(self.concurrent_downloads)
        
        async with aiohttp.ClientSession() as session:
            tasks = [self._download_single_pdf(session, judgment, semaphore, log_func) for judgment in judgments]
            await asyncio.gather(*tasks)

    async def _download_single_pdf(
        self, 
        session: aiohttp.ClientSession, 
        judgment: Judgment, 
        semaphore: asyncio.Semaphore,
        log_func: Callable[[str], None]
    ):
        async with semaphore:
            try:
                dt = None
                try:
                    dt = datetime.strptime(judgment.judgment_date, "%d-%m-%Y")
                except:
                    dt = datetime.now()

                year_str = str(dt.year)
                month_str = dt.strftime("%B")
                date_str = dt.strftime("%d-%m-%Y")
                
                target_dir = self.download_dir / year_str / month_str / date_str
                target_dir.mkdir(parents=True, exist_ok=True)

                if judgment.neutral_citation:
                    file_name = f"{judgment.neutral_citation}.pdf"
                else:
                    raw_name = judgment.pdf_url.split('/')[-1]
                    file_name = unquote(raw_name)
                    if not file_name.endswith(".pdf"):
                        file_name += ".pdf"

                file_path = target_dir / file_name
                judgment.local_path = str(file_path)

                if file_path.exists() and file_path.stat().st_size > 0:
                    log_func(f"⏩ Skipping {file_name} (exists)")
                    return

                # Download
                async with session.get(judgment.pdf_url, timeout=60) as response:
                    response.raise_for_status()
                    with open(file_path, 'wb') as f:
                        async for chunk in response.content.iter_chunked(8192):
                            f.write(chunk)
                
                log_func(f"✅ Downloaded {file_name}")

            except Exception as e:
                log_func(f"❌ Failed to download {judgment.pdf_url}: {str(e)}")
