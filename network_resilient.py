"""
===================================================
  network_resilient.py
  Library untuk handle jaringan lemot / putus
===================================================
Cara pakai di script lain:
    from network_resilient import resilient_get, wait_for_network, ResilientDriver
"""

import time
import random
import logging
from functools import wraps
from datetime import datetime, timedelta

# ============================================================
# KONFIGURASI DEFAULT (bisa di-override dari luar)
# ============================================================

DEFAULT_CONFIG = {
    "max_retries"        : 5,        # Maksimal percobaan ulang
    "retry_delay_min"    : 5,        # Jeda minimum antar retry (detik)
    "retry_delay_max"    : 15,       # Jeda maksimum antar retry (detik)
    "network_timeout"    : 30,       # Timeout per request (detik)
    "network_wait_min"   : 30,       # Jeda minimum saat jaringan mati (detik)
    "network_wait_max"   : 120,      # Jeda maksimum saat jaringan mati (detik)
    "max_network_wait"   : 600,      # Maksimal total tunggu jaringan (detik) = 10 menit
    "page_load_timeout"  : 30,       # Timeout load halaman browser (detik)
}

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger("network_resilient")


# ============================================================
# CEK KONEKSI INTERNET
# ============================================================

def cek_internet(timeout=5) -> bool:
    """Cek apakah internet tersedia dengan ping ke Google DNS."""
    import socket
    try:
        socket.setdefaulttimeout(timeout)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("8.8.8.8", 53))
        return True
    except (socket.error, OSError):
        return False


def wait_for_network(config: dict = None) -> bool:
    """
    Tunggu sampai jaringan pulih.
    Menampilkan countdown dan info ke user.
    Return True kalau jaringan pulih, False kalau timeout habis.
    """
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    max_wait   = cfg["max_network_wait"]
    wait_min   = cfg["network_wait_min"]
    wait_max   = cfg["network_wait_max"]

    start_time = datetime.now()
    deadline   = start_time + timedelta(seconds=max_wait)
    attempt    = 0

    log.warning("🔴 JARINGAN TERPUTUS atau SANGAT LEMOT")
    log.warning(f"   Akan coba reconnect sampai {deadline.strftime('%H:%M:%S')} "
                f"(maks {max_wait//60} menit)")

    while datetime.now() < deadline:
        attempt += 1
        wait_sec = random.uniform(wait_min, wait_max)

        log.info(f"   ⏳ Percobaan #{attempt} — tunggu {wait_sec:.0f} detik...")

        # Countdown tiap 10 detik
        elapsed = 0
        while elapsed < wait_sec:
            sisa = wait_sec - elapsed
            if sisa > 10:
                time.sleep(10)
                elapsed += 10
                log.info(f"      Sisa tunggu: {sisa-10:.0f} detik... (Ctrl+C untuk hentikan)")
            else:
                time.sleep(sisa)
                break

        # Cek internet lagi
        if cek_internet():
            log.info("🟢 JARINGAN PULIH! Melanjutkan scraping...\n")
            return True
        else:
            sisa_waktu = (deadline - datetime.now()).seconds
            log.warning(f"   ❌ Masih tidak ada koneksi. Sisa waktu tunggu: {sisa_waktu//60}m {sisa_waktu%60}s")

    log.error("🔴 JARINGAN TIDAK PULIH dalam batas waktu. Proses dihentikan.")
    log.error("   Data yang sudah terkumpul telah disimpan. Jalankan ulang untuk melanjutkan.")
    return False


# ============================================================
# DECORATOR RETRY
# ============================================================

def with_retry(func=None, config: dict = None):
    """
    Decorator untuk otomatis retry kalau fungsi gagal karena network error.
    
    Contoh pakai:
        @with_retry
        def buka_halaman(driver, url): ...
        
        @with_retry(config={"max_retries": 3})
        def buka_halaman(driver, url): ...
    """
    cfg = {**DEFAULT_CONFIG, **(config or {})}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(1, cfg["max_retries"] + 1):
                try:
                    return fn(*args, **kwargs)

                except KeyboardInterrupt:
                    raise  # Jangan catch Ctrl+C

                except Exception as e:
                    last_error = e
                    err_str = str(e).lower()

                    # Deteksi jenis error
                    is_network = any(keyword in err_str for keyword in [
                        "timeout", "timed out", "connection", "network",
                        "refused", "reset", "broken", "unreachable",
                        "err_internet", "err_name_not_resolved",
                        "incompleteread", "chunkedencoding",
                        "econnreset", "econnrefused"
                    ])

                    if attempt == cfg["max_retries"]:
                        log.error(f"❌ Gagal setelah {cfg['max_retries']}x percobaan: {e}")
                        raise

                    if is_network:
                        log.warning(f"🌐 Network error (percobaan {attempt}/{cfg['max_retries']}): {type(e).__name__}")

                        # Cek apakah internet benar-benar mati
                        if not cek_internet():
                            pulih = wait_for_network(cfg)
                            if not pulih:
                                raise RuntimeError("Jaringan tidak pulih. Hentikan proses.") from e
                        else:
                            # Internet ada tapi lemot — jeda dulu
                            delay = random.uniform(cfg["retry_delay_min"], cfg["retry_delay_max"])
                            log.info(f"   ⏳ Jeda {delay:.0f} detik sebelum retry...")
                            time.sleep(delay)
                    else:
                        # Error lain (bukan network) — jeda pendek saja
                        delay = random.uniform(2, 5)
                        log.warning(f"⚠️  Error non-network (percobaan {attempt}/{cfg['max_retries']}): {type(e).__name__}: {e}")
                        log.info(f"   ⏳ Retry dalam {delay:.0f} detik...")
                        time.sleep(delay)

            raise last_error
        return wrapper

    # Support pakai @with_retry tanpa argumen
    if func is not None:
        return decorator(func)
    return decorator


# ============================================================
# WRAPPER DRIVER SELENIUM YANG RESILIENT
# ============================================================

class ResilientDriver:
    """
    Wrapper di atas Selenium WebDriver yang otomatis retry
    kalau load halaman gagal karena jaringan.
    
    Contoh pakai:
        rd = ResilientDriver(driver, config={"max_retries": 4})
        rd.get("https://maps.google.com/...")
    """

    def __init__(self, driver, config: dict = None):
        self.driver = driver
        self.cfg    = {**DEFAULT_CONFIG, **(config or {})}
        self.driver.set_page_load_timeout(self.cfg["page_load_timeout"])

    def get(self, url: str, wait_after: float = 2.0):
        """Buka URL dengan otomatis retry kalau timeout."""
        cfg = self.cfg

        for attempt in range(1, cfg["max_retries"] + 1):
            try:
                self.driver.get(url)
                time.sleep(wait_after)
                return  # Sukses

            except KeyboardInterrupt:
                raise

            except Exception as e:
                err_str = str(e).lower()
                log.warning(f"🌐 Gagal buka halaman (percobaan {attempt}/{cfg['max_retries']}): {type(e).__name__}")

                if attempt == cfg["max_retries"]:
                    log.error(f"❌ Halaman tidak bisa dibuka setelah {cfg['max_retries']}x: {url}")
                    raise

                # Cek koneksi
                if not cek_internet():
                    pulih = wait_for_network(cfg)
                    if not pulih:
                        raise RuntimeError("Jaringan tidak pulih.") from e
                else:
                    delay = random.uniform(cfg["retry_delay_min"], cfg["retry_delay_max"])
                    log.info(f"   ⏳ Retry dalam {delay:.0f} detik...")
                    time.sleep(delay)

    def find_element(self, by, value):
        return self.driver.find_element(by, value)

    def find_elements(self, by, value):
        return self.driver.find_elements(by, value)

    def execute_script(self, script, *args):
        return self.driver.execute_script(script, *args)

    def quit(self):
        try:
            self.driver.quit()
        except: pass

    def __getattr__(self, name):
        """Fallback ke driver asli untuk method lain."""
        return getattr(self.driver, name)


# ============================================================
# CHECKPOINT MANAGER — Simpan & lanjut dari posisi terakhir
# ============================================================

class CheckpointManager:
    """
    Simpan progress scraping ke file JSON.
    Kalau script mati/crash, bisa lanjut dari query terakhir.
    
    Contoh pakai:
        cp = CheckpointManager("checkpoint.json")
        cp.mark_done("toko bunga Jakarta")   # tandai query selesai
        cp.is_done("toko bunga Jakarta")     # True/False
        cp.save_data(all_data)               # simpan data sementara
        all_data = cp.load_data()            # load data yang sudah ada
    """

    def __init__(self, checkpoint_file: str = "checkpoint.json", data_file: str = "checkpoint_data.json"):
        import json, os
        self.checkpoint_file = checkpoint_file
        self.data_file       = data_file
        self._json           = json
        self._os             = os
        self.state           = self._load_state()

    def _load_state(self) -> dict:
        import json
        if self._os.path.exists(self.checkpoint_file):
            try:
                with open(self.checkpoint_file, "r", encoding="utf-8") as f:
                    state = json.load(f)
                done = state.get("done_queries", [])
                log.info(f"📂 Checkpoint ditemukan: {len(done)} query sudah selesai")
                return state
            except Exception:
                pass
        return {"done_queries": [], "started_at": datetime.now().isoformat()}

    def _save_state(self):
        import json
        self.state["last_updated"] = datetime.now().isoformat()
        with open(self.checkpoint_file, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)

    def is_done(self, query: str) -> bool:
        return query in self.state.get("done_queries", [])

    def mark_done(self, query: str):
        if query not in self.state["done_queries"]:
            self.state["done_queries"].append(query)
        self._save_state()
        log.info(f"✅ Checkpoint disimpan: '{query}'")

    def save_data(self, data: list):
        import json
        with open(self.data_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load_data(self) -> list:
        import json
        if self._os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                log.info(f"📂 Data lama dimuat: {len(data)} item")
                return data
            except Exception:
                pass
        return []

    def clear(self):
        """Hapus checkpoint setelah scraping selesai sempurna."""
        for f in [self.checkpoint_file, self.data_file]:
            if self._os.path.exists(f):
                self._os.remove(f)
        log.info("🗑️  Checkpoint dihapus (scraping selesai sempurna)")