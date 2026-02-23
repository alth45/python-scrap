"""
===================================================
  SCRAPER KAFE JABODETABEK - Selenium
  + Network Resilient & Auto Checkpoint
===================================================
Cara pakai:
1. pip install selenium
2. Taruh chromedriver.exe di folder ini
3. python scraper.py

Kalau berhenti di tengah jalan:
- Data tersimpan otomatis
- Jalankan lagi → otomatis lanjut dari query terakhir
"""

import csv
import json
import re
import time
import random
from datetime import datetime

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

# Import library resilient kita
from network_resilient import (
    ResilientDriver,
    CheckpointManager,
    with_retry,
    wait_for_network,
    log,
)

# ============================================================
# KONFIGURASI
# ============================================================

SEARCH_QUERIES = [
    "kafe Jakarta Pusat",
    "kafe Jakarta Selatan",
    "kafe Jakarta Utara",
    "kafe Jakarta Barat",
    "kafe Jakarta Timur",
    "kafe Bogor",
    "kafe Depok",
    "kafe Tangerang",
    "kafe Tangerang Selatan",
    "kafe Bekasi",
    "coffee shop Jakarta Pusat",
    "coffee shop Jakarta Selatan",
    "coffee shop Jakarta Utara",
    "coffee shop Jakarta Barat",
    "coffee shop Jakarta Timur",
    "coffee shop Bogor",
    "coffee shop Depok",
    "coffee shop Tangerang",
    "coffee shop Bekasi",
    "cafe aesthetic Jakarta",
    "cafe aesthetic Bogor",
    "cafe aesthetic Depok",
    "cafe aesthetic Tangerang",
    "cafe aesthetic Bekasi",
]

OUTPUT_CSV       = "kafe_jabodetabek.csv"
OUTPUT_JSON      = "kafe_jabodetabek.json"
CHROMEDRIVER     = "chromedriver.exe"   # Path ke chromedriver
MAX_PER_QUERY    = 40
MIN_DELAY        = 2.0
MAX_DELAY        = 4.0

# Konfigurasi network resilient
NET_CONFIG = {
    "max_retries"      : 4,
    "retry_delay_min"  : 5,
    "retry_delay_max"  : 15,
    "page_load_timeout": 30,
    "network_wait_min" : 30,
    "network_wait_max" : 90,
    "max_network_wait" : 600,   # Tunggu max 10 menit kalau internet mati
}


# ============================================================
# HELPER
# ============================================================

def jeda():
    time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))

def jeda_pendek():
    time.sleep(random.uniform(0.8, 1.5))

def extract_email(text):
    pattern = r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}'
    emails  = re.findall(pattern, text)
    skip    = ['sentry', 'example', 'noreply', 'google', 'schema', 'wix', 'wordpress']
    valid   = [e for e in emails if not any(s in e.lower() for s in skip)]
    return valid[0] if valid else ""

def buat_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument("--window-size=1280,800")
    options.add_argument("--lang=id-ID")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/145.0.0.0 Safari/537.36"
    )
    service = Service(CHROMEDRIVER)
    raw     = webdriver.Chrome(service=service, options=options)
    raw.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

    # Bungkus dengan ResilientDriver
    return ResilientDriver(raw, config=NET_CONFIG)


# ============================================================
# SCRAPING DETAIL TOKO
# ============================================================

def ambil_detail(rd: ResilientDriver, store_url: str) -> dict:
    detail = {
        "alamat": "", "telepon": "", "website": "",
        "jam_buka": "", "rating": "", "jumlah_review": "",
        "foto_url": "", "email": ""
    }
    try:
        rd.get(store_url, wait_after=random.uniform(2.5, 3.5))

        try:
            el = rd.find_element(By.CSS_SELECTOR, 'button[data-item-id="address"]')
            detail["alamat"] = el.text.strip()
        except: pass

        try:
            el = rd.find_element(By.CSS_SELECTOR, 'button[data-item-id^="phone"]')
            detail["telepon"] = el.text.strip()
        except: pass

        try:
            el = rd.find_element(By.CSS_SELECTOR, 'a[data-item-id="authority"]')
            detail["website"] = el.get_attribute("href") or ""
        except: pass

        try:
            el = rd.find_element(By.CSS_SELECTOR, 'div.F7nice span[aria-hidden="true"]')
            detail["rating"] = el.text.strip()
        except: pass

        try:
            el = rd.find_element(By.XPATH, '//div[@class="F7nice"]//span[contains(@aria-label,"ulasan") or contains(@aria-label,"review")]')
            angka = re.findall(r'[\d.,]+', el.text)
            if angka:
                detail["jumlah_review"] = angka[0].replace(".", "").replace(",", "")
        except: pass

        try:
            el = rd.find_element(By.CSS_SELECTOR, 'table.eK4R0e')
            detail["jam_buka"] = el.text.strip().replace("\n", " | ")
        except:
            try:
                el = rd.find_element(By.CSS_SELECTOR, 'div[aria-label*="buka"] table, div[aria-label*="hours"] table')
                detail["jam_buka"] = el.text.strip().replace("\n", " | ")
            except: pass

        try:
            el = rd.find_element(By.CSS_SELECTOR, 'button[jsaction*="heroHeaderImage"] img')
            detail["foto_url"] = el.get_attribute("src") or ""
        except:
            try:
                el = rd.find_element(By.CSS_SELECTOR, 'div.RZ66Rb img')
                detail["foto_url"] = el.get_attribute("src") or ""
            except: pass

    except Exception as e:
        log.warning(f"⚠️  Error ambil detail: {e}")
    return detail


def ambil_email_dari_website(rd: ResilientDriver, website_url: str) -> str:
    if not website_url:
        return ""
    try:
        rd.get(website_url, wait_after=random.uniform(1.5, 2.5))
        body  = rd.find_element(By.TAG_NAME, "body").text
        email = extract_email(body)
        if email:
            return email
        for path in ["/contact", "/kontak", "/about", "/tentang-kami"]:
            try:
                rd.get(website_url.rstrip("/") + path, wait_after=1.5)
                body  = rd.find_element(By.TAG_NAME, "body").text
                email = extract_email(body)
                if email:
                    return email
            except: continue
    except: pass
    return ""


# ============================================================
# SCRAPING SATU QUERY
# ============================================================

def scrape_query(query: str, existing_names: set) -> list:
    log.info(f"🔍 Query: '{query}'")
    hasil = []
    rd    = buat_driver()

    try:
        url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}/"
        rd.get(url, wait_after=random.uniform(3, 4))

        # Scroll panel
        no_new     = 0
        prev_count = 0
        for _ in range(20):
            items = rd.find_elements(By.CSS_SELECTOR, 'div[role="feed"] > div > div > a')
            if MAX_PER_QUERY and len(items) >= MAX_PER_QUERY:
                break
            try:
                panel = rd.find_element(By.CSS_SELECTOR, 'div[role="feed"]')
                rd.execute_script("arguments[0].scrollTop += 1500", panel)
                time.sleep(random.uniform(1.5, 2))
                new_count = len(rd.find_elements(By.CSS_SELECTOR, 'div[role="feed"] > div > div > a'))
                if new_count == prev_count:
                    no_new += 1
                    if no_new >= 3:
                        break
                else:
                    no_new = 0
                prev_count = new_count
            except: break

        items = rd.find_elements(By.CSS_SELECTOR, 'div[role="feed"] > div > div > a')
        log.info(f"  📋 {len(items)} tempat ditemukan")

        store_list = []
        for item in items[:MAX_PER_QUERY]:
            try:
                nama = (item.get_attribute("aria-label") or "").strip()
                href = item.get_attribute("href") or ""
                if nama and href:
                    store_list.append((nama, href))
            except: continue

        for idx, (nama, href) in enumerate(store_list):
            if nama in existing_names:
                log.info(f"  [{idx+1}] ⏭️  Skip duplikat: {nama}")
                continue

            log.info(f"  [{idx+1}/{len(store_list)}] ☕ {nama}")
            detail = ambil_detail(rd, href)
            jeda_pendek()

            if detail["website"]:
                log.info(f"         🌐 Cek email...")
                detail["email"] = ambil_email_dari_website(rd, detail["website"])

            kafe = {
                "nama"         : nama,
                "alamat"       : detail["alamat"],
                "telepon"      : detail["telepon"],
                "website"      : detail["website"],
                "email"        : detail["email"],
                "rating"       : detail["rating"],
                "jumlah_review": detail["jumlah_review"],
                "jam_buka"     : detail["jam_buka"],
                "foto_url"     : detail["foto_url"],
                "sumber_query" : query,
                "scraped_at"   : datetime.now().isoformat(),
            }
            hasil.append(kafe)
            existing_names.add(nama)

            # Kembali ke list
            rd.get(url, wait_after=random.uniform(2, 3))
            try:
                panel  = rd.find_element(By.CSS_SELECTOR, 'div[role="feed"]')
                scroll = min(idx // 5 + 1, 10)
                for _ in range(scroll):
                    rd.execute_script("arguments[0].scrollTop += 1500", panel)
                    time.sleep(0.4)
            except: pass

    except KeyboardInterrupt:
        log.warning("⛔ Dihentikan manual (Ctrl+C). Data yang sudah ada tetap tersimpan.")
        raise
    except RuntimeError as e:
        log.error(f"🔴 {e}")
    except Exception as e:
        log.error(f"❌ Error query '{query}': {e}")
    finally:
        rd.quit()

    log.info(f"  ✅ {len(hasil)} tempat baru dari query ini")
    return hasil


# ============================================================
# SIMPAN DATA
# ============================================================

def simpan_csv(data: list, filename: str):
    if not data: return
    with open(filename, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
    log.info(f"💾 CSV: {filename} ({len(data)} baris)")

def simpan_json(data: list, filename: str):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log.info(f"💾 JSON: {filename} ({len(data)} item)")


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 55)
    print("  SCRAPER KAFE JABODETABEK (Selenium)")
    print(f"  Mulai: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 55)

    # Inisialisasi checkpoint
    cp = CheckpointManager(
        checkpoint_file="checkpoint.json",
        data_file="checkpoint_data.json"
    )

    # Load data yang sudah ada (kalau ada)
    all_data       = cp.load_data()
    existing_names = set(item["nama"] for item in all_data)

    if existing_names:
        log.info(f"▶️  Lanjut dari sebelumnya: {len(all_data)} data sudah ada\n")

    try:
        for query in SEARCH_QUERIES:
            # Skip query yang sudah selesai
            if cp.is_done(query):
                log.info(f"⏭️  Skip (sudah selesai): '{query}'")
                continue

            hasil = scrape_query(query, existing_names)
            all_data.extend(hasil)

            # Simpan data + tandai query selesai
            simpan_csv(all_data, OUTPUT_CSV)
            simpan_json(all_data, OUTPUT_JSON)
            cp.save_data(all_data)
            cp.mark_done(query)

            jeda_detik = random.uniform(5, 10)
            log.info(f"\n⏳ Jeda {jeda_detik:.0f} detik...\n")
            time.sleep(jeda_detik)

    except KeyboardInterrupt:
        log.warning("\n⛔ Dihentikan. Data tersimpan, checkpoint aktif.")
        log.warning("   Jalankan lagi untuk melanjutkan dari posisi terakhir.")
        simpan_csv(all_data, OUTPUT_CSV)
        simpan_json(all_data, OUTPUT_JSON)
        return

    # Selesai sempurna → hapus checkpoint
    cp.clear()

    print("\n" + "=" * 55)
    print(f"  ✅ SELESAI! Total: {len(all_data)} kafe unik")
    print(f"  📁 {OUTPUT_CSV} dan {OUTPUT_JSON}")
    print("=" * 55)


if __name__ == "__main__":
    main()