import logging
import time
import os
import asyncio
import json
import re
from functools import lru_cache
from pathlib import Path
from sheet_prices import SheetPrices
from urllib.error import URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from datetime import datetime, timedelta
from threading import Thread

# Flask Web Server
try:
    from flask import Flask
    app = Flask(__name__)
    
    @app.route('/')
    def home():
        return "Bot is running successfully!"
    
    def run_server():
        port = int(os.environ.get("PORT", 10000))
        app.run(host='0.0.0.0', port=port)
    
    def keep_alive():
        t = Thread(target=run_server)
        t.daemon = True
        t.start()
except ImportError:
    print("Warning: Flask not installed - running without web server")
    def keep_alive():
        pass

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputFile,
    Update,
)
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)
from telegram.request import HTTPXRequest

# ---------------------------------------------------------
# Secure Configuration - Environment Variables Only
# ---------------------------------------------------------
# Bot Token - Required
TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is not configured in environment variables.")

# Admin User ID - Required
ADMIN_USER_ID_STR = os.getenv("ADMIN_USER_ID")
if not ADMIN_USER_ID_STR:
    raise RuntimeError("ADMIN_USER_ID is not configured in environment variables.")
ADMIN_USER_ID = int(ADMIN_USER_ID_STR)

# Notification Channel ID - Required
NOTIFICATION_CHANNEL_ID_STR = os.getenv("NOTIFICATION_CHANNEL_ID")
if not NOTIFICATION_CHANNEL_ID_STR:
    raise RuntimeError("NOTIFICATION_CHANNEL_ID is not configured in environment variables.")
NOTIFICATION_CHANNEL_ID = int(NOTIFICATION_CHANNEL_ID_STR)

# Non-sensitive Information
STORE_EMAIL = "Atpledgestore@Gmail.com"
WHATSAPP_NUMBER = "218925869198"
WHATSAPP_URL = f"https://wa.me/{WHATSAPP_NUMBER}"

TELEGRAM_URL = "https://t.me/ATPLEdge"
INSTAGRAM_URL = 'https://www.instagram.com/captsalemyousuf'
TIKTOK_URL = 'https://www.tiktok.com/@capt_salemfyousuf'
PINTEREST_URL = 'https://www.pinterest.com/atpledge/'
YOUTUBE_URL = 'https://www.youtube.com/@ATPL-EDGE'









class DoNotFollowCoverRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@lru_cache(maxsize=24)
def payhip_cover_bytes(url):
    # Only published image assets already matched to this catalog, not user-supplied URLs.
    if not re.fullmatch(r"https://pe56d\.s3\.amazonaws\.com/[0-9A-Za-z_-]+\.jpg", url):
        raise ValueError("Unrecognized catalog cover location")
    maximum = 2_000_000
    request = Request(url, headers={"User-Agent": "ATPL-EDGE-catalog-image"})
    opener = build_opener(DoNotFollowCoverRedirects())
    with opener.open(request, timeout=7) as response:
        image = response.read(maximum + 1)
    if len(image) > maximum or not image.startswith(b"\xff\xd8\xff") or not image.endswith(b"\xff\xd9"):
        raise ValueError("Catalog cover was not a complete JPEG")
    return image


async def catalog_photo_argument(cover):
    if cover == "local_tc_manual":
        data = await asyncio.to_thread(Path(__file__).with_name("tc-manual-cover.jpg").read_bytes)
        return InputFile(data, filename="cover.jpg")
    if cover.startswith("https://pe56d.s3.amazonaws.com/"):
        # Payhip delivers the original with a generic MIME type. Upload it as a JPEG photo explicitly.
        data = await asyncio.to_thread(payhip_cover_bytes, cover)
        return InputFile(data, filename="cover.jpg")
    # Older catalog rows still use Telegram file IDs.
    return cover



class SecretRedactingFormatter(logging.Formatter):
    """Mask the bot credential in messages, arguments and formatted tracebacks."""

    _telegram_url_token = re.compile(
        r"(?i)(https?://api\.telegram\.org/bot)[0-9]+(?::|%3a)[A-Za-z0-9_-]+"
    )

    def format(self, record):
        text = super().format(record)
        return self._telegram_url_token.sub(r"\1[REDACTED]", text).replace(TOKEN, "[REDACTED]")


# httpx includes the full Telegram API URL in its request log by default.
# Keep app startup/health logs, but suppress routine HTTP request/transport logs.
_log_handler = logging.StreamHandler()
_log_handler.setFormatter(SecretRedactingFormatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
logging.basicConfig(handlers=[_log_handler], level=logging.INFO, force=True)
for _http_logger in ("httpx", "httpcore"):
    logging.getLogger(_http_logger).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

completed_orders = {}
order_history = {}

BACKUP_FILE = "orders_backup.json"


# ---------------------------------------------------------
# Backup System
# ---------------------------------------------------------
def save_order_backup(order_data):
    try:
        with open(BACKUP_FILE, 'a', encoding='utf-8') as f:
            f.write(json.dumps(order_data, ensure_ascii=False) + '\n')
        logger.info("Order backup saved")
    except Exception as e:
        logger.error(f"Failed to save backup: {e}")

def load_order_history():
    try:
        if os.path.exists(BACKUP_FILE):
            with open(BACKUP_FILE, 'r', encoding='utf-8') as f:
                for line in f:
                    try:
                        order = json.loads(line)
                        order_history[order.get('order_id')] = order
                    except:
                        continue
            logger.info(f"Loaded {len(order_history)} orders")
    except Exception as e:
        logger.error(f"Failed to load backup: {e}")

# ---------------------------------------------------------
# Cart Management
# ---------------------------------------------------------



# ---------------------------------------------------------
# Admin Notification System
# ---------------------------------------------------------

# ---------------------------------------------------------
# Cart Expiry Notifications
# ---------------------------------------------------------


# ---------------------------------------------------------
# Sales Report
# ---------------------------------------------------------
async def sales_report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_USER_ID:
        await update.message.reply_text("This command is for the admin only.")
        return
    await update.message.reply_text(f"Historical Telegram records: {len(order_history)}. Current sales, if any, are in the Payhip dashboard.")


# ---------------------------------------------------------
# Order History
# ---------------------------------------------------------
async def orders_history_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    previous = [o for o in order_history.values() if o.get("user_id") == user_id]
    await update.message.reply_text(history_label(previous), reply_markup=get_shop_categories_keyboard())


def history_label(previous):
    rows = ["Previous Telegram orders. New orders are in your Payhip receipts and account."]
    if not previous:
        rows.append("No previous Telegram orders found.")
    for item in previous[-10:]:
        rows.append(f"{item.get('order_id', 'No reference')} | {item.get('date', 'Date not available')} | {len(item.get('items') or [])} item(s)")
    return "\n".join(rows)


# ---------------------------------------------------------
# Books Database - PLACEHOLDER
# ---------------------------------------------------------
# ---------------------------------------------------------
# 2. Books & Videos Database (Including Free Aviation Books)
# ---------------------------------------------------------
BOOKS_DATABASE = {
    # ------------------ 1. CAE Oxford ATPL 2020 Collection ------------------
    "book_cae_bundle": {'category_id': 'cat_cae_2020', 'category_name': '📚 CAE Oxford ATPL 2020 Collection', 'title': 'CAE Oxford ATPL 2020 Bundle | 15 Books', 'details': '15 study PDFs from the CAE Oxford ATPL 2020 series: Airframes and Systems; Air Law; Electrics and Electronics; Powerplant; Instrumentation; Mass and Balance; Performance; Flight Planning and Monitoring; Human Performance and Limitations; Meteorology; General Navigation; Radio Navigation; Operational Procedures; Principles of Flight; and Communications. €182.10 separately; save €27.31 (15%).', 'cover_url': 'https://pe56d.s3.amazonaws.com/o_1kahpfeom1goj30b14skbb2dfch.jpg'},
    "book_cae_1": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Air Law (Book 1)",
        "details": "A foundational textbook for the EASA ATPL theoretical knowledge exams.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5ng3n1tji5v1u69t2hcgg1a.jpg",
        "file_url": "https://drive.google.com/file/d/1BgU09ppp50tnp9qYiAc8om4W91Ly4lkW/view?usp=sharing",
    },
    "book_cae_2": {'category_id': 'cat_cae_2020', 'category_name': '📚 CAE Oxford ATPL 2020 Collection', 'title': 'Airframes and Systems (Book 2)', 'details': 'Book 2 in the CAE Oxford ATPL 2020 series, covering airframe design, materials, structures, hydraulics, and aircraft systems. Available as a standalone PDF or in the 15-book CAE Oxford ATPL 2020 bundle.', 'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5nghk8eau1e9tqukfbs1o201a.jpg'},
    "book_cae_3": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Electrics and Electronics (Book 3)",
        "details": "A core textbook for the EASA ATPL theoretical syllabus covering aircraft electrical systems.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5ngvu31kvksv5sopai59t21a.jpg",
        "file_url": "https://drive.google.com/file/d/1Hk70YozTtOFeXcw1ImmI1pjuGXRqyLEu/view?usp=sharing",
    },
    "book_cae_4": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Powerplant (Book 4)",
        "details": "A core textbook covering principles and systems of piston and gas turbine engines.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nhep713bb103sj9f1kkmdr11a.jpg",
        "file_url": "https://drive.google.com/file/d/1VudloRQD6DnLTriuKoXgL4TnYYYClYQv/view?usp=sharing",
    },
    "book_cae_5": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Instrumentation (Book 5)",
        "details": "A core textbook covering the complete range of aircraft instrumentation.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nhthg1do41a65ap41odq1nol1a.jpg",
        "file_url": "https://drive.google.com/file/d/14E4JvEGDqdSqYRKzjuWdy1gDi79OVPE3/view?usp=sharing",
    },
    "book_cae_6": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Mass and Balance (Book 6)",
        "details": "A core textbook covering aircraft weight and balance management.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nib431b4a1ck82dd1qot54l1a.jpg",
        "file_url": "https://drive.google.com/file/d/1B9-kAttiNbDq0xQ4o3KCTT_SQDGKby3Y/view?usp=sharing",
    },
    "book_cae_7": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Performance (Book 7)",
        "details": "CAE Oxford ATPL 2020 reference on aircraft performance.",
        "price_usd": 12.99,
        # Add the original cover and configure authorized delivery before enabling checkout for this title.
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka66ulkfj67q6n9ro1p3m1drn1a.jpg",
        "delivery_pending": True,
    },
    "book_cae_8": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Flight Planning and Monitoring (Book 8)",
        "details": "A core textbook covering essential knowledge and calculations for flight planning.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5niop3186l9va1b9b154oi9g1a.jpg",
        "file_url": "https://drive.google.com/file/d/122zaA2aE8cOYBEo58srwch80fHjpYXSm/view?usp=sharing",
    },
    "book_cae_9": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Human Performance and Limitations (Book 9)",
        "details": "A core textbook covering physiological and psychological factors affecting pilot performance.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5njoum15j61vss1bkk1hmbdrt1a.jpg",
        "file_url": "https://drive.google.com/file/d/1FElgozWqKWOfcpiCA0hZdP5gMgs5BKhy/view?usp=sharing",
    },
    "book_cae_10": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Meteorology (Book 10)",
        "details": "A core textbook covering essential meteorological knowledge for pilots.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nk88613nl128v4v3o6kqnp1a.jpg",
        "file_url": "https://drive.google.com/file/d/14HXeXJ8nxFg66Vc5iJiYgwscWg5oM8T5/view?usp=sharing",
    },
    "book_cae_11": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "General Navigation (Book 11)",
        "details": "A core textbook covering navigation, map projections, dead reckoning, and wind triangles.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nkmuiv03dnabtrpsb1u2b1a.jpg",
        "file_url": "https://drive.google.com/file/d/1655IZ4RSpZXzCvvZS5xFtjGVwAhHL_jC/view?usp=sharing",
    },
    "book_cae_12": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Radio Navigation (Book 12)",
        "details": "A core textbook covering radio-navigation theory and systems.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nl5kfns4i0910hi1vgkd5n1a.jpg",
        "file_url": "https://drive.google.com/file/d/1p7HsEalhLnXL70wWjqIMzBUsXdUjAHz0/view?usp=sharing",
    },
    "book_cae_13": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Operational Procedures (Book 13)",
        "details": "A core textbook covering regulations for commercial flight operations.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nlk5qntm1vnra2h1on9ie1a.jpg",
        "file_url": "https://drive.google.com/file/d/1WOXLk6UUhq9WB08pYHLJBnTCTUj501sd/view?usp=sharing",
    },
    "book_cae_14": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Principles of Flight (Book 14)",
        "details": "A core textbook covering aerodynamic principles and flight controls.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nm4vg180l1oq21035qhl1aro1a.jpg",
        "file_url": "https://drive.google.com/file/d/1toikJxKABy37-7Po3MSk-5W6Oc7aMKLv/view?usp=sharing",
    },
    "book_cae_15": {
        "category_id": "cat_cae_2020",
        "category_name": "📚 CAE Oxford ATPL 2020 Collection",
        "title": "Communications (Book 15)",
        "details": "A core textbook covering radiotelephony procedures and standard phraseology.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nmj7r1c52lvn1b101j422bh1a.jpg",
        "file_url": "https://drive.google.com/file/d/11nY9tR1vKa_kuSmuq-LDntZKNPJaTehY/view?usp=sharing",
    },

    # ------------------ 2. CAE Oxford ATPL 2014 Collection ------------------
    "book_cae2014_bundle": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'CAE Oxford ATPL 2014 Bundle | 14 Books',
        "details": 'All 14 volumes from the CAE Oxford ATPL 2014 collection, including the combined Mass and Balance / Performance volume. €111.86 separately; €95.08 as a bundle, saving €16.78 (15%).',
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka8i7aig1mfn1vg619it18i015ul7.jpg',
        "price_usd": 71.331456,
    },
    "book_cae2014_1": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Air Law',
        "details": 'The standalone Air Law volume covers international agreements, flight crew licensing, rules of the air, and air traffic services. Book 1 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5nnhl218a41lko16cbb1k1md81a.jpg',
    },
    "book_cae2014_2": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Airframes and Systems',
        "details": 'The standalone Airframes and Systems volume covers aircraft structures, landing gear, flight controls, hydraulics, pressurization and fuel systems. Book 2 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5no008jpc1n271qthg401jm61a.jpg',
    },
    "book_cae2014_3": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Electrics and Electronics',
        "details": 'The standalone Electrics and Electronics volume covers aircraft DC and AC electrical systems, including batteries, alternators, transformers and logic gates. Book 3 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5noe7812a9oqu7s71euhtsa1a.jpg',
    },
    "book_cae2014_4": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Powerplant',
        "details": 'The standalone Powerplant volume covers aircraft piston engines and gas turbines, including propellers, fuel systems, thrust and auxiliary power units. Book 4 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5nosf4180u1kkpgl61t42126p1a.jpg',
    },
    "book_cae2014_5": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Instrumentation',
        "details": 'The standalone Instrumentation volume covers flight instruments, pitot-static systems, gyroscopes, flight management systems and automatic flight controls. Book 5 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5npb4m1ci4s9s1arqp418uq1a.jpg',
    },
    "book_cae2014_6": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Mass and Balance / Performance',
        "details": 'This combined volume covers aircraft loading and mass-and-balance calculations, followed by take-off, climb, cruise, descent and landing performance for Class A and Class B aircraft. Book 6 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5nsauh1828mcu1jec1gnnuqv1a.jpg',
    },
    'book_cae2014_8': {'category_id': 'cat_cae_2014',
     'category_name': '📚 CAE Oxford ATPL 2014 Collection',
     'title': 'ATPL Flight Planning and Monitoring | CAE Oxford 2014 (PDF)',
     'details': 'This CAE Oxford 2014 ATPL Flight Planning and Monitoring textbook covers essential '
                'flight planning knowledge. In the CAE Oxford ATPL 2014 collection. This title is part '
                'of the 14-volume CAE Oxford ATPL 2014 collection.',
     'price_usd': 5.99,
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5nsq1r1l4312u810u3teq1o1c1a.jpg',
     'file_url': 'https://drive.google.com/file/d/1dn9zytYld-e3Omp7KLTLjH8xdznoSrsx/view?usp=sharing'},
    "book_cae2014_9": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Human Performance and Limitations',
        "details": 'The standalone Human Performance and Limitations volume covers pilot physiology and human factors, including vision, fatigue, decision-making and crew resource management. Book 8 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5npprvhbratkg77moerfv1a.jpg',
    },
    "book_cae2014_10": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Meteorology',
        "details": 'The standalone Meteorology volume covers the atmosphere, pressure systems, clouds, winds, icing and thunderstorms, plus aviation weather reports and forecasts. Book 9 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5nq8fv1ohlc0bhl454ldcu1a.jpg',
    },
    "book_cae2014_11": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'General Navigation',
        "details": 'The standalone General Navigation volume covers great circles and rhumb lines, the navigation computer, wind calculations, chart projections, time and plotting. Book 10 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5nt8n02ui1amt10cc1hqci971a.jpg',
    },
    "book_cae2014_12": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Radio Navigation',
        "details": 'The standalone Radio Navigation volume covers radio propagation, navigation aids including VOR, ILS and DME, radar, area navigation and GNSS. Book 11 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5ntno7t64bab12tbnj91a6b1a.jpg',
    },
    "book_cae2014_13": {
        "category_id": 'cat_cae_2014',
        "category_name": '📚 CAE Oxford ATPL 2014 Collection',
        "title": 'Operational Procedures',
        "details": 'The standalone Operational Procedures volume covers the 2014 edition’s treatment of operator requirements, all-weather operations and operational hazards such as windshear and wake turbulence. Book 12 in the 2014 edition. This title is part of the 14-volume CAE Oxford ATPL 2014 collection.',
        "price_usd": 5.99,
        "cover_url": 'https://pe56d.s3.amazonaws.com/o_1ka5nu6p9qa219q81r8ina411o71a.jpg',
    },
    'book_cae2014_14': {'category_id': 'cat_cae_2014',
     'category_name': '📚 CAE Oxford ATPL 2014 Collection',
     'title': 'ATPL Principles of Flight | CAE Oxford 2014 (PDF)',
     'details': 'Study aerodynamics with the CAE Oxford 2014 ATPL Principles of Flight textbook. In '
                'the CAE Oxford ATPL 2014 collection. This title is part of the 14-volume CAE Oxford '
                'ATPL 2014 collection.',
     'price_usd': 5.99,
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5nulal1n84ofg1suk15t0d611a.jpg',
     'file_url': 'https://drive.google.com/file/d/1N9i_GQpWJtKOXXs5sCl68MUJ33o5TWNT/view?usp=sharing'},
    'book_cae2014_15': {'category_id': 'cat_cae_2014',
     'category_name': '📚 CAE Oxford ATPL 2014 Collection',
     'title': 'ATPL Communications | CAE Oxford 2014 (PDF)',
     'details': 'This CAE Oxford 2014 ATPL Communications textbook covers radiotelephony procedures '
                'and phraseology. In the CAE Oxford ATPL 2014 collection. This title is part of the '
                '14-volume CAE Oxford ATPL 2014 collection.',
     'price_usd': 5.99,
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5nv3mddcg1ihp1ijq6q6q5i1a.jpg',
     'file_url': 'https://drive.google.com/file/d/1K24-dqh-v04K-YzH0sAek5E9FWP3w6DN/view?usp=sharing'},

    # ------------------ 3. FAA Books ------------------
    "book_faa_1": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Aeronautical Chart User's Guide (12th Edition)",
        "details": "A comprehensive FAA guide to understanding all symbols and terms on U.S. aviation charts, covering VFR and IFR charts, terminal procedures, and airspace classifications. It is an essential reference for novice and experienced pilots alike.",
        "price_usd": 11.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka65vrdm41uu6efeood11q21a.jpg",
        "file_url": "https://drive.google.com/file/d/1RoxMzn7AQo73FCaPXTbnCUUGeMeWa3gS/view?usp=sharing",
    },
    "book_faa_2": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Pilot's Handbook of Aeronautical Knowledge (FAA-H-8083-25)",
        "details": "An official FAA handbook that provides essential, foundational knowledge for all pilots, from students to those seeking advanced certification. It covers a broad spectrum of topics including aerodynamics, aircraft systems, flight instruments, weather theory, and airspace regulations, serving as a primary reference for pilot training.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka660bncjfjdijqlh0v7oh1a.jpg",
        "file_url": "https://drive.google.com/file/d/1xQelM_6c1_SEi27n-tXPXtU89HWdEKn2/view?usp=sharing",
    },
    "book_faa_3": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Aviation Maintenance Technician Handbook – Airframe, Volume 1 (FAA-H-8083-31)",
        "details": "The official FAA handbook for A&P mechanics covering airframe structures and systems. Volume 1 includes topics on construction, assembly, fabric covering, structural repairs, and welding. It supports preparation for the FAA Knowledge and O&P exams.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka660tp4rn1lh81qdd1e4e5ju1a.jpg",
        "file_url": "https://drive.google.com/file/d/1uzU2EI1MzPaDMZmT_hDXCJfd3jJM0xI1/view?usp=sharing",
    },
    "book_faa_4": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Aviation Maintenance Technician Handbook – Powerplant, Volume 2 (FAA-H-8083-32)",
        "details": "The official FAA handbook for A&P mechanics preparing for the Powerplant certification. Volume 2 covers critical engine systems and procedures, including lubrication and cooling systems, propellers, engine removal and replacement, engine fire protection systems, and engine maintenance and operation.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka661e6o1cpk1usbt0911jfvqi1a.jpg",
        "file_url": "https://drive.google.com/file/d/1Hdpe8dKg24QGAxf6h3COHxc789eHqYg8/view?usp=sharing",
    },
    "book_faa_5": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Aviation Maintenance Technician Handbook – General (FAA-H-8083-30)",
        "details": "The official FAA handbook for A&P mechanic certification, covering foundational topics common to both Airframe and Powerplant ratings. It includes subjects such as mathematics, physics, aircraft drawings, weight and balance, materials and processes, electricity, inspection, ground operations, and regulations. This volume also includes a comprehensive glossary, which contains the definitions you provided.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka661v3cp9a15a2ul44pm1d6v1a.jpg",
        "file_url": "https://drive.google.com/file/d/1YoPhT3tIgde3bncIlX1xPzaqdkB-aQeZ/view?usp=sharing",
    },
    "book_faa_6": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Aviation Weather (Advisory Circular AC 00-6A)",
        "details": "The official FAA advisory circular providing essential weather knowledge for pilots and flight operations personnel. The book is divided into two parts: Part I covers weather facts every pilot should know, while Part II contains special topics on high altitude, Arctic, tropical, and soaring weather.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka662gsk1e4h1ev412bi1hl01uco1a.jpg",
        "file_url": "https://drive.google.com/file/d/1bDZUzjmpqOKMlnWnsdGBLHXKVGHa0rcr/view?usp=sharing",
    },
    'book_faa_7': {'category_id': 'cat_faa_books',
     'category_name': '📘 FAA Books',
     'title': 'Aircraft Weight and Balance Handbook | FAA-H-8083-1B (PDF)',
     'details': 'A handbook on aircraft weighing, loading and center-of-gravity calculations. Catalog '
                'version: FAA-H-8083-1B (2016). Check current FAA publications for operational '
                'guidance.',
     'price_usd': 14.99,
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka663bo61cvgk6k1rbrguj10ik1a.jpg',
     'file_url': 'https://drive.google.com/file/d/1sbiAVuz1Es0PDYivyCUk6PnP2Fff6Z5j/view?usp=sharing'},
    "book_faa_8": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Risk Management Handbook (FAA-H-8083-2)",
        "details": "An official FAA handbook designed to help pilots recognize and manage risk through the application of practical tools and strategies. It covers essential topics such as identifying hazards, assessing and mitigating risk, aeronautical decision-making, threat and error management, and automation, all aimed at reducing the 85% of aviation accidents attributed to 'pilot error'.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka663s0r1hedgoo1nck9it1jpu1a.jpg",
        "file_url": "https://drive.google.com/file/d/17gGPVHSsduvC67DTbOaYedaRZu_0tv6v/view?usp=sharing",
    },
    "book_faa_9": {
    "category_id": "cat_faa_books",
    "category_name": "📘 FAA Books",
    "title": "Airplane Flying Handbook (FAA-H-8083-3B)",
    "details": "The official FAA guide for pilots, covering everything from ground operations and basic flight maneuvers to stalls, spins, takeoffs, landings, and emergency procedures. It is an essential reference for student pilots and those preparing for additional certificates.",
    "price_usd": 14.99,
    "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka664c4l17k96k111ne1k3cht61a.jpg",
    "file_url": "https://drive.google.com/file/d/1wvTHog8W85Ub_VXl51rLpYpAL_KVNOwt/view?usp=sharing",
        },
    "book_faa_10": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Weight-Shift Control Aircraft Flying Handbook (FAA-H-8083-5)",
        "details": "The official FAA handbook that introduces the basic knowledge and skills essential for piloting weight-shift control (WSC) aircraft. Flight control of these aircraft depends on the wing's ability to deform flexibly rather than on the use of control surfaces. This handbook is for student pilots, as well as those pursuing more advanced pilot certificates.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka664sq31ava5cs14jc11nf1raa1a.jpg",
        "file_url": "https://drive.google.com/file/d/1-9FchobueyG1Ur0xYdff7mgDgE0Qt52a/view?usp=sharing",
    },
    "book_faa_11": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Advanced Avionics Handbook (FAA-H-8083-6)",
        "details": "The official FAA technical reference for pilots operating aircraft with advanced avionics, including integrated 'glass cockpit' systems. It covers Primary Flight Displays (PFD), Multi-Function Displays (MFD), moving maps, cockpit weather, terrain awareness, and traffic data.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka665d0geat11fpgoo1dfm1cq31a.jpg",
        "file_url": "https://drive.google.com/file/d/1-auzW7h7G_yZhICCxjH6eWt1ErbQPlki/view?usp=sharing",
    },
    "book_faa_12": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Aviation Instructor's Handbook (FAA-H-8083-9A)",
        "details": "The official FAA guide for flight, ground, and aviation maintenance instructors. It covers the fundamentals of teaching and learning, focusing on aeronautical knowledge and skills to help educators effectively train the next generation of pilots and create a safety-focused learning environment.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka665tgij0amhr21j1ohljvr1a.jpg",
        "file_url": "https://drive.google.com/file/d/12FP13Cnh5PRvSk9ks9lH1RelLtrBJpMO/view?usp=sharing",
    },
    "book_faa_13": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Instrument Flying Handbook (FAA-H-8083-15A)",
        "details": "The official FAA guide for pilots training for an instrument rating, as well as instrument-rated pilots wishing to improve their knowledge and skills. The handbook covers the National Airspace System, ATC procedures, human factors, aerodynamics, instrument flight techniques, navigation systems, and IFR flight operations.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka666oimitg1s6p19eg1dr7m721a.jpg",
        "file_url": "https://drive.google.com/file/d/1lVBsJhjZQxoY1LHWgpmHWq587rMUkfuq/view?usp=sharing",
    },
    "book_faa_14": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Flight Navigator Handbook (FAA-H-8083-18)",
        "details": "The official FAA reference for air navigation, covering how to measure and chart the earth, use flight instruments for navigation, and handle preflight planning and in-flight procedures, along with a celestial computation sheet.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka6678vigr28311276e26b581a.jpg",
        "file_url": "https://drive.google.com/file/d/1C3hbCEzbvi3ivirAVzj4HLJWRUOyPXyq/view?usp=sharing",
    },
    "book_faa_15": {
        "category_id": "cat_faa_books",
        "category_name": "📘 FAA Books",
        "title": "Pilot's Handbook of Aeronautical Knowledge (FAA-H-8083-25B)",
        "details": "An official FAA handbook providing essential, foundational knowledge for all pilots, from student pilots to those seeking advanced certification. It covers a broad spectrum of topics including principles of flight, aircraft systems, weather theory, airspace, navigation, and aeronautical decision-making.",
        "price_usd": 14.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka667p5h7ke1u4a1t3laftk011a.jpg",
        "file_url": "https://drive.google.com/file/d/16RqKgJ-_Gbl4YEu5840k4j3sXt0O6X6z/view?usp=sharing",
    },

    # ------------------ 4. ASA Pilot Manuals & Guides ------------------
    "book_asa_1": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "The Pilot's Manual: Access to Flight",
        "details": "A comprehensive digital training manual for pilots pursuing Private Pilot and Instrument Rating certifications together.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5fcb0eluvfcc1pb26at7r81a.jpg",
        "file_url": "https://drive.google.com/file/d/1LB1glY3PPsp7k7AeiQWVMeZ0UvC5dG3N/view?usp=sharing",
    },
    "book_asa_2": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Aeronautical Chart User's Guide, 13th Edition",
        "details": "The definitive FAA reference for understanding all symbols and information on U.S. aviation charts.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5ms4m994p1vml6tau3u1bu1a.jpg",
        "file_url": "https://drive.google.com/file/d/1hdUn_xLORCEO32bmGJip1Pb-rBFO40WV/view?usp=sharing",
    },
    "book_asa_3": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Aircraft Dispatcher Oral Exam Guide",
        "details": "An exam preparation guide for the FAA Aircraft Dispatcher certificate.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n078a1a3b6j713991n56i3v1a.jpg",
        "file_url": "https://drive.google.com/file/d/1WY5ws-asrRMmhMzdgofCHC16XIhbkdet/view?usp=sharing",
    },
    "book_asa_4": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Airline Transport Pilot Test Prep 2020",
        "details": "A study guide for the FAA Airline Transport Pilot and Aircraft Dispatcher Knowledge Exams.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n1dq61q7e1d9c1jvd1fhi4ua1a.jpg",
        "file_url": "https://drive.google.com/file/d/1l91Gc2HiAQA5WC9kB7nulUMydaYM2TBH/view?usp=sharing",
    },
    "book_asa_5": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Checklist for Success: Airline Interview",
        "details": "A step-by-step interview preparation guide for aspiring airline pilots.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n221e1ankvcqcf11edbscd1a.jpg",
        "file_url": "https://drive.google.com/file/d/1cSW0DeEWrm1NMYcxTtJ6dwsqSHbVONzP/view?usp=sharing",
    },
    "book_asa_6": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Fly the Wing: Flight Training Handbook",
        "details": "A comprehensive textbook on operating transport-category airplanes.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n2fc61q7saak1i137cs1a721a.jpg",
        "file_url": "https://drive.google.com/file/d/1Z7NAri8m7Aq_Kos6Q1ZOl5EHp98RWaNg/view?usp=sharing",
    },
    "book_asa_7": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Instrument Rating Test Prep 2017",
        "details": "An FAA exam study guide containing over 900 sample questions.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n2t9e7jv13j7132sntq1btk1a.jpg",
        "file_url": "https://drive.google.com/file/d/1u20ITt8yOxvzu1C058FoLVReshR17Sa1/view?usp=sharing",
    },
    "book_asa_8": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Practical Aviation & Aerospace Law",
        "details": "A comprehensive textbook providing foundational legal knowledge.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5fch9154h11ds3ak1jvtrc21a.jpg",
        "file_url": "https://drive.google.com/file/d/1YSu33WoyBlmN-FEwtXxzli9f4i1WdBzp/view?usp=sharing",
    },
    "book_asa_9": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Say Again, Please: Radio Communications",
        "details": "A practical guide to mastering aviation radio communications.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n3c0l1oos1v9f6nmtr9jtu1a.jpg",
        "file_url": "https://drive.google.com/file/d/14pKkDi8ilyOI5qxxGufe0XU7cM-AGPue/view?usp=sharing",
    },
    'book_asa_10': {'category_id': 'cat_asa_pilot',
     'category_name': '✈️ ASA Pilot Manuals & Guides',
     'title': "ASA The Turbine Pilot's Flight Manual, 3rd edition (PDF)",
     'details': 'Prepare for a move from piston aircraft to turbine-powered aircraft. Gregory N. Brown '
                'and Mark J. Holt explain turbine engines, aircraft systems, and the operating '
                'concepts pilots encounter in turboprops and jets. Read it before a transition course '
                'or use it to revisit the theory after training.',
     'price_usd': 12.99,
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fdlec1lnr1npkq9rakjieb1a.jpg',
     'file_url': 'https://drive.google.com/file/d/1-c_4wkDYk1Ms2Zhzgh3e4QFUXFHIvHjc/view?usp=sharing'},
    "book_asa_11": {
        "category_id": "cat_asa_pilot",
        "category_name": "✈️ ASA Pilot Manuals & Guides",
        "title": "Pilots In Command: Your Best Trip, Every Trip",
        "details": "A leadership and professionalism guide for airline pilots.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n3p5p19rc1u2vdjr1m351ra71a.jpg",
        "file_url": "https://drive.google.com/file/d/103mOUIjSZVV_7snCi5CM5WLeSm6yCylS/view?usp=sharing",
    },

    # ------------------ 5. CAE Oxford ATPL CBT Videos ------------------
    'video_cbt_bundle': {'category_id': 'cat_cbt_videos',
     'category_name': '🎬 CAE Oxford ATPL CBT Videos',
     'title': 'CAE Oxford ATPL CBT Complete Video Library (All 17 Subjects)',
     'details': 'The complete collection of all 17 ATPL ground school subjects, featuring a total of '
                '662 instructional videos covering all core aviation disciplines for comprehensive '
                'pilot training.',
     'price_usd': 239.2,
     'cover_url': 'AgACAgQAAxkBAAIC6GqTHhZGgXICROEQmWLO40fQV2zzAAIIEWsbw7WYUKAviCMjOI8KAQADAgADeQADPQQ',
     'file_url': 'https://drive.google.com/drive/folders/bundle_link_placeholder'},
    "video_cbt_1": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Meteorology - CBT Video Course",
        "details": "Interactive visual instruction containing 60 videos on pressure systems, fronts, icing, and thunderstorm hazards.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIC7GqTHknOJmFDy6O-31mXC1-aZfzAAAIKEWsbw7WYUE5FVdsTvtE0AQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_met_link/view?usp=sharing"
    },
    "video_cbt_2": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Principles of Flight - CBT Video Course",
        "details": "Comprehensive computer-based training video series featuring 59 videos covering advanced aerodynamics and flight mechanics.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIC6mqTHi3v_0zr9_9GXhjmqHbS8-WgAAIJEWsbw7WYUPab9taoBOlmAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_pof_link/view?usp=sharing"
    },
    "video_cbt_3": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Airframes & Systems - CBT Video Course",
        "details": "Visual walkthrough containing 67 videos of hydraulic, pneumatic, landing gear, and flight control systems.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIC7mqTHmm5GPGcmdZJ8algOIFQXtVDAAILEWsbw7WYUJDYcS3BTwt5AQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_airframes_link/view?usp=sharing"
    },
    "video_cbt_4": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "AC Electrics - CBT Video Course",
        "details": "Detailed instructional series featuring 16 videos covering alternating current generation, distribution, and protection systems.",
        "price_usd": 19.99,
        "cover_url": "AgACAgQAAxkBAAIC8GqTHolj96rE-ECiKBcpiM5WX907AAIMEWsbw7WYUCoh0hsKxjoIAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_ac_electrics_link/view?usp=sharing"
    },
    "video_cbt_5": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Autoflight - CBT Video Course",
        "details": "Specialized training program consisting of 13 videos explaining flight directors, autopilot architectures, and autoland systems.",
        "price_usd": 19.99,
        "cover_url": "AgACAgQAAxkBAAIC8mqTHqNqlE0N0k7xCT7kPXAgW3jKAAIOEWsbw7WYUNdkIWZvp9tUAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_autoflight_link/view?usp=sharing"
    },
    "video_cbt_6": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Communication - CBT Video Course",
        "details": "Essential radiotelephony module featuring 19 videos covering VFR/IFR communication procedures and phraseology.",
        "price_usd": 19.99,
        "cover_url": "AgACAgQAAxkBAAIC9GqTHsXsYkJ-xTImZKbxu7lHhVCeAAIPEWsbw7WYUObKJT19aeZmAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_comm_link/view?usp=sharing"
    },
    "video_cbt_7": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "DC Electrics - CBT Video Course",
        "details": "Targeted instructional guide featuring 23 videos on direct current circuits, batteries, and aircraft electrical buses.",
        "price_usd": 19.99,
        "cover_url": "AgACAgQAAxkBAAIC9mqTHuHfVHpLc3wCeSzYVe5KYjFFAAIQEWsbw7WYUGDsoJXEuNowAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_dc_electrics_link/view?usp=sharing"
    },
    "video_cbt_8": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Flight Planning - CBT Video Course",
        "details": "Comprehensive operational training series containing 40 videos focused on fuel management, route planning, and CFP documentation.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIC-GqTHworzzU7_G4BSva_uE2wC-9bAAISEWsbw7WYUFeMpWu1UvFFAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_flight_planning_link/view?usp=sharing"
    },
    "video_cbt_9": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "General Navigation - CBT Video Course",
        "details": "In-depth navigational training program featuring 115 videos covering the Earth, magnetism, charts, time, and dead reckoning.",
        "price_usd": 29.99,
        "cover_url": "AgACAgQAAxkBAAIC-mqTHx0IcCoXKTfPX8hYYmpzi0cZAAITEWsbw7WYULU9m2HLfZ8xAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_gen_nav_link/view?usp=sharing"
    },
    "video_cbt_10": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Instruments - CBT Video Course",
        "details": "Technical instruction series comprising 46 videos explaining pitot-static instruments, gyros, IRS, and electronic flight instrument systems.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIC_GqTHzZOGj7YFNlm_11HeENrFhYcAAIUEWsbw7WYUCybkOVVAVzqAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_instruments_link/view?usp=sharing"
    },
    "video_cbt_11": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Mass & Balance - CBT Video Course",
        "details": "Structured curriculum featuring 16 videos covering loading criteria, center of gravity calculations, and structural limitations.",
        "price_usd": 19.99,
        "cover_url": "AgACAgQAAxkBAAIC_mqTH1Qam0mSmFxLP9ub2hMgOdqJAAIVEWsbw7WYULlkCKpLCBwSAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_mass_balance_link/view?usp=sharing"
    },
    "video_cbt_12": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Operational Procedures - CBT Video Course",
        "details": "Regulatory and operational guidelines featuring 38 videos covering emergency procedures, dangerous goods, and low visibility operations.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIDAAFqkx9lgR6gRwnic_65uCUyvFDHxAACFhFrG8O1mFALStJKTFZbVQEAAwIAA3kAAz0E",
        "file_url": "https://drive.google.com/file/d/sample_op_proced_link/view?usp=sharing"
    },
    "video_cbt_13": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Performance - CBT Video Course",
        "details": "Advanced performance analysis series consisting of 52 videos covering takeoff, climb, cruise, and landing performance calculations.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIDAmqTH388nknG7szBdFKsgq2ip0ADAAIXEWsbw7WYUPuCppXWs0UzAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_performance_link/view?usp=sharing"
    },
    "video_cbt_14": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Piston Engine - CBT Video Course",
        "details": "Mechanical breakdown series containing 33 videos detailing reciprocating engine construction, fuel systems, and ignition.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIDBGqTH5p6hcLT4b30qOKGqVYjV6LtAAIYEWsbw7WYUIsehKMr3fLSAQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_piston_engine_link/view?usp=sharing"
    },
    "video_cbt_15": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Radio Navigation - CBT Video Course",
        "details": "Electronic navigation training module featuring 28 videos covering VOR, ADF, DME, ILS, and radar principles.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIDBmqTH7O4lzG9KAkosQ1ltRCX11iHAAIZEWsbw7WYUNVGa5uEiRq8AQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_radio_nav_link/view?usp=sharing"
    },
    "video_cbt_16": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Turbine Engines - CBT Video Course",
        "details": "Comprehensive turbine theory guide consisting of 32 videos explaining gas turbine components, compressors, and thrust generation.",
        "price_usd": 24.99,
        "cover_url": "AgACAgQAAxkBAAIDCGqTH8p00rdQhbEMbWNZrEe0X8PRAAIaEWsbw7WYUNcPmzD87Fa7AQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_turbine_engines_link/view?usp=sharing"
    },
    "video_cbt_17": {
        "category_id": "cat_cbt_videos",
        "category_name": "🎬 CAE Oxford ATPL CBT Videos",
        "title": "Warning - CBT Video Course",
        "details": "Safety systems overview featuring 6 videos on stall warnings, GPWS, and TCAS alerts.",
        "price_usd": 14.99,
        "cover_url": "AgACAgQAAxkBAAIDCmqTH-Ed1TszHSVp1VpTf4m_6XDVAAIbEWsbw7WYUJldk_Yws_R-AQADAgADeQADPQQ",
        "file_url": "https://drive.google.com/file/d/sample_warning_link/view?usp=sharing"
    },

    # ------------------ 6. Free Aviation Books ------------------
    "book_free_1": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Procedures for Air Navigation Services – Air Traffic Management (Doc 4444)",
        "details": "The official ICAO manual specifying air traffic control procedures in detail. It is a fundamental reference for air traffic controllers and flight crews operating internationally, covering separation minima, ATS surveillance services, emergency procedures, and air traffic control clearances.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n6uogjfdbh1ch51ff412ll1a.jpg",
        "file_url": "https://drive.google.com/file/d/1eCHfTjCJWileQPnQ3MBMgmfK5wcJzbd3/view?usp=sharing"
    },
    "book_free_3": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Procedures for Air Navigation Services - ICAO Abbreviations and Codes (Doc 8400)",
        "details": "The official ICAO document that specifies standardized abbreviations and codes for worldwide use in international aeronautical telecommunication and in aeronautical information documents.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n7dda10cl1oag1viigf36791a.jpg",
        "file_url": "https://drive.google.com/file/d/1DIyh6gHoXumJPQryz0_CL9m6glTh_p5a/view?usp=sharing"
    },
    "book_free_4": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Manual of Radiotelephony (Doc 9432)",
        "details": "The official ICAO manual that establishes the standard phraseology and communication procedures for aeronautical radiotelephony, detailing distress (MAYDAY) and urgency (PAN PAN) situations.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n7saq1pki10be1b1q1vao3he1a.jpg",
        "file_url": "https://drive.google.com/file/d/14rSaSdEEvI8WxBb_rUps2UZB1_gfX8Hx/view?usp=sharing"
    },
    "book_free_5": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Manual of Air Traffic Services Data Link Applications (Doc 9694)",
        "details": "An ICAO guidance document introducing concepts of data link-based ATS like ADS, CPDLC, and DFIS.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n8al8nk91o751l31s881b9v1a.jpg",
        "file_url": "https://drive.google.com/file/d/1dPlaydnWFPi1jKC1YuVKju9s8g1rCt9r/view?usp=sharing"
    },
    "book_free_6": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Manual of Aircraft Accident and Incident Investigation - Part I (Doc 9756)",
        "details": "The official ICAO manual providing the framework for establishing an independent accident investigation authority for prevention.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n8ostl8i1h0b1aqr15a113hb1a.jpg",
        "file_url": "https://drive.google.com/file/d/18yXDaemY1i3JZV_TiWabqwHSBieuKoPh/view?usp=sharing"
    },
    "book_free_7": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Global Navigation Satellite System (GNSS) Manual (Doc 9849)",
        "details": "The official ICAO manual providing guidance on the implementation and general overview of GNSS.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5ne1fe5v1et111mp9q2qcs1a.jpg",
        "file_url": "https://drive.google.com/file/d/155xFWIg13GV-vtGYjIGKUpLUNo48FxNM/view?usp=sharing"
    },
    "book_free_8": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Performance-based Communication and Surveillance (PBCS) Manual (Doc 9869)",
        "details": "Provides the framework for managing communication and surveillance performance according to RCP and RSP specifications.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n9e89ii41l8e1mqsp2u16091a.jpg",
        "file_url": "https://drive.google.com/file/d/1kerK4wjYrbL3V2I93vGnruDjbNRodmnE/view?usp=sharing"
    },
    "book_free_9": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "RNP AR Procedure Design Manual (Doc 9905)",
        "details": "Provides technical criteria for designing RNP AR instrument approach and departure procedures.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n9sh01dov1ofjkes2ejr51a.jpg",
        "file_url": "https://drive.google.com/file/d/13_xZzXu5GzZxQN-aPKGFMdLVFHlOKXNa/view?usp=sharing"
    },
    "book_free_10": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Procedures for Air Navigation Services – Aerodromes (Doc 9981)",
        "details": "Specifies detailed operational procedures for aerodrome operators, complementing Annex 14.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5na9dg1h8717g11hr1tqs1atb1a.jpg",
        "file_url": "https://drive.google.com/file/d/1zM9q-b1k02vkNTIlRJDc1UmW9DsocjAt/view?usp=sharing"
    },
    'book_free_11': {
        'category_id': 'cat_free_books',
        'category_name': '🎁 Free Aviation Books',
        'title': 'Performance-based Navigation (PBN) Operational Approval Manual | ICAO Doc 9997 (PDF)',
        'details': 'Second edition (2015) of ICAO Doc 9997, the Performance-based Navigation (PBN) Operational Approval Manual. Original English-language PDF, 150 pages. Check current ICAO and local authority requirements before operational use.',
        'price_usd': 0.0,
        'cover_url': 'https://pe56d.s3.amazonaws.com/o_1kahaeoc9l81ue91iq1gognbj1f.jpg',
    },
    "book_free_12": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Manual on Remotely Piloted Aircraft Systems (RPAS) (Doc 10019)",
        "details": "Provides guidance for introducing RPAS into non-segregated airspace and at aerodromes.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nanjb1pmak7pqip8crbp1a.jpg",
        "file_url": "https://drive.google.com/file/d/18PHENLvwL2KUW8Tcfz61WVDsbHfiz0u2/view?usp=sharing"
    },
    'book_free_13': {
        'category_id': 'cat_free_books',
        'category_name': '🎁 Free Aviation Books',
        'title': 'Aircraft Operations, Volume II | ICAO Doc 8168, 5th Edition (2006) (PDF)',
        'details': 'Fifth edition (2006) of ICAO Doc 8168, Volume II, Construction of Visual and Instrument Flight Procedures. Original English-language PDF, 840 pages. This is the 2006 edition; check current ICAO publications before operational use.',
        'price_usd': 0.0,
        'cover_url': 'https://pe56d.s3.amazonaws.com/o_1kahabshd35bodk1r3s1e8o1hq01f.jpg',
    },
    "book_free_14": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Cabin Crew Safety Training Manual (Doc 10002)",
        "details": "Provides competency-based training guidance for cabin crew members regarding safety and emergency procedures.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nb5eg1hi21a9018c91g2f1ea71a.jpg",
        "file_url": "https://drive.google.com/file/d/1mddBZSKG0ueibECnakPUYMOKmotV8fQj/view?usp=sharing"
    },
    # Keep the original ID so buttons on older Telegram messages still resolve safely.
    'book_free_15': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'payhip_price_eur': '5.99',
     'title': 'Macmillan Check Your Aviation English (PDF)',
     'details': 'Practise the communication skills behind aviation English proficiency. Henry Emery '
                'and Andy Roberts organise the book into 30 units covering routine and non-routine '
                'aviation situations, with work on vocabulary and clear communication. Use it to '
                'support ICAO language proficiency practice, not as a test or proof of compliance. '
                'This listing is for the book in PDF format; audio is not included.',
     'price_usd': 0.0,
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fdqh61h73e7v1jv7bca1d3m1a.jpg',
     'file_url': 'https://drive.google.com/file/d/1wZ7E4xXYlsRVn3UYesuDYqATyMNJkCwv/view?usp=sharing'},
    "book_free_16": {
        "category_id": "cat_free_books",
        "category_name": "🎁 Free Aviation Books",
        "title": "Flightpath: Aviation English for Pilots and ATCOs (Student's Book)",
        "details": "The definitive course for pilots and air traffic controllers needing ICAO Level 4 proficiency. PDF only. Audio CDs and DVD are not included.",
        "price_usd": 0.0,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5nbja8dqh178f1i796keok41a.jpg",
        "file_url": "https://drive.google.com/file/d/1AYX5gPPjesaujVkSTg-pDaoSw8cPlvA4/view?usp=sharing"
    },

    # ------------------ 7. Aviation Books ------------------
    'book_aviation_1': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Aviation Books',
     'title': "ASA The Turbine Pilot's Flight Manual, 3rd edition (PDF)",
     'details': 'Prepare for a move from piston aircraft to turbine-powered aircraft. Gregory N. Brown '
                'and Mark J. Holt explain turbine engines, aircraft systems, and the operating '
                'concepts pilots encounter in turboprops and jets. Read it before a transition course '
                'or use it to revisit the theory after training.',
     'price_usd': 12.99,
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fdlec1lnr1npkq9rakjieb1a.jpg',
     'file_url': 'https://drive.google.com/file/d/1-c_4wkDYk1Ms2Zhzgh3e4QFUXFHIvHjc/view?usp=sharing'},
    "book_aviation_3": {
        "category_id": "cat_aviation_books",
        "category_name": "📖 Aviation Books",
        "title": "Weather Flying by Robert N. Buck",
        "details": "An essential pilot's guide to understanding weather patterns and flying safely in adverse conditions.",
        "price_usd": 12.99,
        "cover_url": "https://pe56d.s3.amazonaws.com/o_1ka5n6a3ucj5nso1qva1a7tr7m1a.jpg",
        "file_url": "https://drive.google.com/file/d/1Ag4G9KehOkEF7WIcG006sU4K10O7Yqet/view?usp=sharing",
    },
    'book_aviation_aircraft_command': {'category_id': 'cat_aviation_books', 'category_name': '📖 Essential Aviation Books', 'title': 'Aircraft Command Techniques: Gaining Leadership Skills to Fly the Left Seat', 'details': "Sal J. Fallucco's practical guide for pilots preparing to take the captain's seat. Covers command judgment, crew leadership and using resources in routine and unexpected situations, with scenarios to work through. English PDF, first published by Ashgate in 2002 and reissued by Routledge in 2016.", 'cover_url': 'https://pe56d.s3.amazonaws.com/o_1kahq9h5f1egl9ku1pfmj3k1b2a1f.jpg'},
    'book_aviation_flight_history': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': 'Flight: The Complete History of Aviation | R.G. Grant (PDF)',
     'details': 'An illustrated history of aviation by R.G. Grant, from early experiments with powered '
                'flight to the development of commercial aviation, aircraft technology and '
                'spaceflight.\n'
                'This listing is for the 2017 updated U.S. edition from DK Publishing, featuring the '
                'Smithsonian on the cover. English-language digital PDF, not a physical book.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka6bqb781qpv7am9b71ciao4q1a.jpg'},
    'book_aviation_avionics_dev': {'category_id': 'cat_aviation_books', 'category_name': '📖 Essential Aviation Books', 'title': 'Avionics: Development and Implementation | Cary R. Spitzer', 'details': 'Cary R. Spitzer, ed. CRC Press, © 2007. The Development and Implementation volume in the Digital Avionics Handbook, Second Edition: modeling, formal methods, hardware reliability, IMA, certification and aircraft case studies. English PDF, 230 pages.', 'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka6c1fjv8nj8e71chk1gud188v1f.jpg'},
    'book_aviation_atpl_formulas': {'category_id': 'cat_aviation_books', 'category_name': '📖 Essential Aviation Books', 'title': 'Formulas / ATPL Theory Summary | Rob Groothuis', 'details': '60-page English revision summary by Rob Groothuis. Formulas and study notes across ATPL theory, including navigation, meteorology, flight planning and performance. A revision aid, not an official syllabus.', 'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka6cc6ebn2410osl8a1vakouo1f.jpg'},
    'book_free_tc_tp1102e': {'category_id': 'cat_free_books', 'category_name': '🎁 Free Aviation Books', 'title': 'Aeroplane Flight Training Manual | Transport Canada', 'details': 'Transport Canada, 4th edition (revised), August 2004, TP1102E. A flight-training reference for student pilots and instructors. The PDF is provided free by the Government of Canada; it may show an archive notice first. ATPL EDGE created this catalog artwork and does not host or sell the manual.', 'cover_url': 'local_tc_manual'},
    # Other live Payhip titles (prices loaded from the private catalog sheet).
    'book_payhip_ugiey': {'category_id': 'cat_free_books',
     'category_name': '🎁 Free Aviation Books',
     'title': 'Jeppesen Guided Flight Discovery: Private Pilot Maneuvers (PDF)',
     'details': 'See how a private pilot maneuver comes together before you practise it in the '
                'airplane. Jeppesen pairs step-by-step explanations with illustrations and points out '
                'common errors to watch for. Use it to brief a lesson with your instructor or review a '
                'maneuver between flights.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fc00k144f8n411or11nr1o8o1a.jpg'},
    'book_payhip_uvwxj': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': 'Wiley Flight Theory and Aerodynamics: A Practical Guide for Operational Safety, 3rd '
              'edition (PDF)',
     'details': 'Explore what the forces of flight mean for aircraft performance and operational '
                'safety. Dole, Lewis, Badick, and Johnson connect aerodynamic principles with real '
                'decisions about stability, control, and the flight envelope. The third edition is '
                'suited to ground school, advanced study, or a pilot looking to revisit the theory '
                'behind a maneuver.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5f4lje1s3q1rnc93h16v7mb11a.jpg'},
    'book_payhip_ygazt': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': 'Oxford Business English Express Series: English for Cabin Crew (PDF)',
     'details': 'Practise the English cabin crew use with passengers and colleagues, from boarding to '
                'in-flight service and unexpected situations. Sue Ellis and Lewis Lansford organise '
                'the course around cabin work so you can build vocabulary and practise it in context. '
                'Use it on your own or as a supplement to classroom training. This listing is for the '
                'book in PDF format; audio is not included.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fdbd1n5deob9vm1l0pvc1a.jpg'},
    'book_payhip_cb6pl': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': 'Cengage General English for Aviation (PDF)',
     'details': 'Build everyday English for the aviation workplace. Cintia Naomi Uemura draws on '
                'situations familiar to pilots, cabin crew, ground staff, and air traffic controllers '
                'so learners can practise language in context. The course suits learners building '
                'general aviation vocabulary before moving on to more specialised language training.\n'
                'PDF only. Audio materials are not included.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fdgb11jhavrikme1hgs10nn1a.jpg'},
    'book_payhip_oe7ui': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': "Pilot's Basics: Rules of Thumb, Aviation Formulae and Factors (PDF)",
     'details': 'Make common aviation calculations easier to do and check away from a calculator. '
                'Gerhard Grohmann brings rules of thumb, formulas, conversion tables, and quick tips '
                'together in one reference. Use the shortcuts for study and cross-checking, and keep '
                'approved aircraft data and exact calculations as the final word.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1kad9vsv612a21cimtn0ga51pkj1a.jpg'},
    'book_payhip_ojcto': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': 'Crew Resource Management, 2nd edition (PDF)',
     'details': 'Study how flight crews communicate, make decisions, and manage workload when the '
                'pressure rises. Edited by Barbara G. Kanki, Robert L. Helmreich, and José Anca, this '
                'second edition brings human-factors research and aviation training into the same '
                'volume. It is suitable for CRM instructors, aviation students, and readers who want '
                'to understand why good teamwork matters in the cockpit.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fe4oo1e331q311ps6igt1bvh1a.jpg'},
    'book_payhip_tnpo4': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': "Pilot's Rules of Thumb: Know the Rules! (PDF)",
     'details': 'Keep common aviation shortcuts, formulas, and mental-math tips in one compact '
                'reference. Art Parma presents quick ways to estimate quantities and check whether a '
                'result makes sense. Use these rules of thumb to practise mental arithmetic and as a '
                'cross-check, not as a substitute for aircraft data or proper planning.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fcmfkike1bhu1pm82vtdpu1a.jpg'},
    'book_payhip_yrdnl': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': 'Jeppesen Aviation Weather, 4th edition (PDF)',
     'details': 'Learn to interpret aviation weather by understanding what produces it. Peter F. '
                'Lester connects atmospheric processes and weather hazards with reports, forecasts, '
                'and flight-planning decisions. The fourth edition is useful for ground school and for '
                'pilots who want a stronger foundation in weather judgment.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fcrpqgtv1bah13np1h66kj01a.jpg'},
    'book_payhip_z09qe': {'category_id': 'cat_aviation_books',
     'category_name': '📖 Essential Aviation Books',
     'title': 'So You Want to Be a Commercial Airline Pilot (PDF)',
     'details': 'Explore what it takes to turn an interest in flying into a career. Captain Jack '
                "Watson's guide, revised by Danielle Thorne, introduces the training path and what "
                'aspiring pilots can expect from the profession. It is a starting point for readers '
                "comparing career options, not a substitute for checking today's licensing "
                'requirements.',
     'cover_url': 'https://pe56d.s3.amazonaws.com/o_1ka5fd68csh817gv22qq5tnjb1a.jpg'},
}
# ---------------------------------------------------------
# Keyboards
# ---------------------------------------------------------
# Product pages verified from the Payhip dashboard. No checkout URLs or delivery URLs.
# Prices are catalog labels; the published product page is authoritative.
PAYHIP_LINKS = {'book_cae_bundle': 'https://payhip.com/b/QLk3Z',
 'book_aviation_aircraft_command': 'https://payhip.com/b/xZESF',
 'book_aviation_flight_history': 'https://payhip.com/b/GkUtc',
 'book_aviation_avionics_dev': 'https://payhip.com/b/JQvgo',
 'book_aviation_atpl_formulas': 'https://payhip.com/b/KBSNP',
 'book_asa_1': 'https://payhip.com/b/yuvhZ',
 'book_asa_10': 'https://payhip.com/b/uv6Qt',
 'book_asa_11': 'https://payhip.com/b/yK24B',
 'book_asa_2': 'https://payhip.com/b/0vYD9',
 'book_asa_3': 'https://payhip.com/b/vRVe6',
 'book_asa_4': 'https://payhip.com/b/BIV1U',
 'book_asa_5': 'https://payhip.com/b/ym2t5',
 'book_asa_6': 'https://payhip.com/b/r0jef',
 'book_asa_7': 'https://payhip.com/b/a0m1N',
 'book_asa_8': 'https://payhip.com/b/yA2xk',
 'book_asa_9': 'https://payhip.com/b/VhPtT',
 'book_aviation_1': 'https://payhip.com/b/uv6Qt',
 'book_aviation_3': 'https://payhip.com/b/tpG3Z',
 'book_cae2014_1': 'https://payhip.com/b/j1sqE',
 'book_cae2014_10': 'https://payhip.com/b/swWZ7',
 'book_cae2014_11': 'https://payhip.com/b/PQWme',
 'book_cae2014_12': 'https://payhip.com/b/qpEFJ',
 'book_cae2014_13': 'https://payhip.com/b/Toij1',
 'book_cae2014_14': 'https://payhip.com/b/FCPiA',
 'book_cae2014_15': 'https://payhip.com/b/FYLIK',
 'book_cae2014_2': 'https://payhip.com/b/IPi2L',
 'book_cae2014_3': 'https://payhip.com/b/GFx0b',
 'book_cae2014_4': 'https://payhip.com/b/r4qbj',
 'book_cae2014_5': 'https://payhip.com/b/jl56v',
 'book_cae2014_6': 'https://payhip.com/b/BIcYG',
 'book_cae2014_8': 'https://payhip.com/b/mrh42',
 'book_cae2014_9': 'https://payhip.com/b/m50TB',
 'book_cae2014_bundle': 'https://payhip.com/b/FvhfW',
 'book_cae_1': 'https://payhip.com/b/RvkZA',
 'book_cae_2': 'https://payhip.com/b/IlPN7',
 'book_cae_10': 'https://payhip.com/b/UfBgP',
 'book_cae_11': 'https://payhip.com/b/uwXeW',
 'book_cae_12': 'https://payhip.com/b/04wk8',
 'book_cae_13': 'https://payhip.com/b/R82yG',
 'book_cae_14': 'https://payhip.com/b/adflQ',
 'book_cae_15': 'https://payhip.com/b/WkVUN',
 'book_cae_3': 'https://payhip.com/b/Jri0m',
 'book_cae_4': 'https://payhip.com/b/HkVmo',
 'book_cae_5': 'https://payhip.com/b/DXVuq',
 'book_cae_6': 'https://payhip.com/b/6Z9FJ',
 'book_cae_7': 'https://payhip.com/b/xSbY1',
 'book_cae_8': 'https://payhip.com/b/QezCc',
 'book_cae_9': 'https://payhip.com/b/W8gbA',
 'book_faa_1': 'https://payhip.com/b/OiTVH',
 'book_faa_10': 'https://payhip.com/b/oWjFl',
 'book_faa_11': 'https://payhip.com/b/GgyON',
 'book_faa_12': 'https://payhip.com/b/59aPG',
 'book_faa_13': 'https://payhip.com/b/FY5lk',
 'book_faa_14': 'https://payhip.com/b/I6b0U',
 'book_faa_15': 'https://payhip.com/b/cgXsM',
 'book_faa_2': 'https://payhip.com/b/XnL9N',
 'book_faa_3': 'https://payhip.com/b/6P29z',
 'book_faa_4': 'https://payhip.com/b/rvDg7',
 'book_faa_5': 'https://payhip.com/b/p56tR',
 'book_faa_6': 'https://payhip.com/b/aBHpv',
 'book_faa_7': 'https://payhip.com/b/4Kwde',
 'book_faa_8': 'https://payhip.com/b/V0ah4',
 'book_faa_9': 'https://payhip.com/b/kERf0',
 'book_free_1': 'https://payhip.com/b/IeLAb',
 'book_free_10': 'https://payhip.com/b/EyqOt',
 'book_free_12': 'https://payhip.com/b/dDykM',
 'book_free_14': 'https://payhip.com/b/WfFVz',
 'book_free_15': 'https://payhip.com/b/rE9qw',
 'book_free_16': 'https://payhip.com/b/f74Ia',
 'book_free_3': 'https://payhip.com/b/r16Y9',
 'book_free_4': 'https://payhip.com/b/vE0uy',
 'book_free_5': 'https://payhip.com/b/N0Iqm',
 'book_free_6': 'https://payhip.com/b/pd3rz',
 'book_free_7': 'https://payhip.com/b/KLBHb',
 'book_free_8': 'https://payhip.com/b/PufEB',
 'book_free_9': 'https://payhip.com/b/fiyFP',
 'book_payhip_ugiey': 'https://payhip.com/b/UgieY',
 'book_payhip_uvwxj': 'https://payhip.com/b/UvWxJ',
 'book_payhip_ygazt': 'https://payhip.com/b/YgAzt',
 'book_payhip_cb6pl': 'https://payhip.com/b/cB6Pl',
 'book_payhip_oe7ui': 'https://payhip.com/b/oE7UI',
 'book_payhip_ojcto': 'https://payhip.com/b/ojCTO',
 'book_payhip_tnpo4': 'https://payhip.com/b/tNpo4',
 'book_payhip_yrdnl': 'https://payhip.com/b/yrDNL',
 'book_free_13': 'https://payhip.com/b/tqpyj',
 'book_free_11': 'https://payhip.com/b/ACRmB',
 'book_payhip_z09qe': 'https://payhip.com/b/z09qE'}
STUDY_PLANNER_PAGE = 'https://payhip.com/b/F5cEU'
OFFICIAL_RESOURCES = {'book_free_tc_tp1102e': ('official_tc_tp1102e', 'https://publications.gc.ca/collections/collection_2024/tc/T52-14-2004-eng.pdf', 'https://publications.gc.ca/site/eng/9.937769/publication.html')}
_COMING_SOON_CARD_IDS = ('book_faa_2', 'book_faa_3')
COMING_SOON_KEYS = frozenset(_COMING_SOON_CARD_IDS)
LEGACY_CARD_ALIASES = {"book_aviation_1": "book_asa_10"}
PRICED_BOOK_KEYS = set(PAYHIP_LINKS) | set(OFFICIAL_RESOURCES)
PRICE_CATALOG = SheetPrices({k: url.rsplit('/', 1)[-1] for k, url in PAYHIP_LINKS.items()} | {k: v[0] for k, v in OFFICIAL_RESOURCES.items()}, STUDY_PLANNER_PAGE.rsplit('/', 1)[-1])


def book_availability_note(key):
    if key in COMING_SOON_KEYS:
        return 'Coming Soon. Not available to purchase yet.'
    if key in OFFICIAL_RESOURCES:
        return 'Free official government resource. The Government of Canada link may display an archive notice before opening the PDF.'
    if key in PAYHIP_LINKS:
        return CATALOG_NOTE
    return 'No Payhip listing is available for this title yet.'


async def planner_caption():
    prices = await PRICE_CATALOG.get()
    price = prices.get('study_planner', 'Current price unavailable')
    return f'Meet the ATPL EDGE Study Planner, a printable PDF on Payhip.\n\nCatalog price: {price}\n\n{CATALOG_NOTE}'


CATALOG_NOTE = "Payhip handles checkout and downloads. The Payhip checkout price is what you pay. Listings that haven't opened yet will show Coming Soon."


def listing_markup(book_id):
    book = BOOKS_DATABASE[book_id]
    rows = []
    if book_id in PAYHIP_LINKS and book_id not in COMING_SOON_KEYS:
        rows.append([InlineKeyboardButton("View on Payhip", url=PAYHIP_LINKS[book_id])])
    elif book_id in OFFICIAL_RESOURCES:
        _, pdf, reference = OFFICIAL_RESOURCES[book_id]
        rows.append([InlineKeyboardButton("Open official free PDF", url=pdf)])
        rows.append([InlineKeyboardButton("Government publication page", url=reference)])
    rows.extend([
        [InlineKeyboardButton("Back to category", callback_data=book["category_id"])],
        [InlineKeyboardButton("Main menu", callback_data="back_to_categories")],
    ])
    return InlineKeyboardMarkup(rows)


def support_markup():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("View Study Planner on Payhip", url=STUDY_PLANNER_PAGE)],
        [InlineKeyboardButton("Main menu", callback_data="back_to_categories")],
    ])

def get_whatsapp_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 Connect via WhatsApp", url=WHATSAPP_URL)],
        [InlineKeyboardButton("⬅️ Return to Main Menu", callback_data="back_to_categories")]
    ])

def get_socials_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📢 Telegram Channel", url=TELEGRAM_URL),
            InlineKeyboardButton("📸 Instagram", url=INSTAGRAM_URL),
        ],
        [
            InlineKeyboardButton("🎵 TikTok", url=TIKTOK_URL),
            InlineKeyboardButton("📌 Pinterest", url=PINTEREST_URL),
        ],
        [InlineKeyboardButton("▶️ YouTube", url=YOUTUBE_URL)],
        [InlineKeyboardButton("⬅️ Return to Main Menu", callback_data="back_to_categories")]
    ])

TERMS_TEXT = 'Terms & Conditions\n\n1. All digital materials are for personal educational use only.\n\n2. Redistribution or commercial resale is strictly prohibited.\n\n3. ATPL EDGE books are digital ebooks, not physical books. We do not offer change-of-mind returns or refunds once digital delivery has begun where you expressly agreed to immediate delivery and acknowledged losing your withdrawal right. This does not affect your statutory rights, including if a file is faulty, missing or not as described.'


def get_shop_categories_keyboard():
    keyboard = [
        [InlineKeyboardButton("🎁 Free Aviation Books", callback_data="cat_free_books")],
        [InlineKeyboardButton("📚 CAE Oxford ATPL 2020 Collection", callback_data="cat_cae_2020")],
        [InlineKeyboardButton("📚 CAE Oxford ATPL 2014 Collection", callback_data="cat_cae_2014")],
        [InlineKeyboardButton("📘 FAA Books", callback_data="cat_faa_books")],
        [InlineKeyboardButton("🎬 CAE Oxford ATPL CBT Videos", callback_data="cat_cbt_videos")],
        [InlineKeyboardButton("✈️ ASA Pilot Manuals & Guides", callback_data="cat_asa_pilot")],
        [InlineKeyboardButton("📖 Essential Aviation Books", callback_data="cat_aviation_books")],
        [InlineKeyboardButton("📋 Order History", callback_data="view_orders")],
        [InlineKeyboardButton("🌐 Connect on Social Media", callback_data="socials_menu")],
        [InlineKeyboardButton("💡 Suggestions & Book Requests", callback_data="suggestions_menu")],
        [InlineKeyboardButton("Support ATPL EDGE", callback_data="donate_menu")],
        [InlineKeyboardButton("Terms & Conditions", callback_data="terms_menu")],
    ]
    return InlineKeyboardMarkup(keyboard)

# ---------------------------------------------------------
# Core Handlers
# ---------------------------------------------------------
async def post_init(application):
    catalog_prices = await PRICE_CATALOG.get()
    if catalog_prices:
        logger.info("ATPL EUR Sheet connected: %s catalog routes", len(catalog_prices))
    else:
        logger.warning("ATPL EUR Sheet could not be verified at startup")
    await application.bot.set_my_commands([
        BotCommand("start", "Open the catalog"),
        BotCommand("shop", "Browse books"),
        BotCommand("orders", "View previous Telegram orders"),
        BotCommand("socials", "Social media"),
        BotCommand("donate", "View the Study Planner on Payhip"),
        BotCommand("terms", "View terms and digital returns"),
        BotCommand("help", "Get help"),
        BotCommand("paysupport", "Get help with a previous payment"),
    ])
    load_order_history()



async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message:
        await update.message.reply_text(f"Welcome to the ATPL EDGE catalog.\n\n{CATALOG_NOTE}", reply_markup=get_shop_categories_keyboard())


async def terms_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message:
        await update.message.reply_text(TERMS_TEXT, reply_markup=get_shop_categories_keyboard())


async def shop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"ATPL EDGE Catalog\n\n{CATALOG_NOTE}\n\nChoose a category:", reply_markup=get_shop_categories_keyboard())


async def cart_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("There is no Telegram cart. Choose your book and open its Payhip page.", reply_markup=get_shop_categories_keyboard())


async def socials_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Find ATPL EDGE on social media:", reply_markup=get_socials_keyboard())


async def donate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(await planner_caption(), reply_markup=support_markup())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"For book or payment support, email {STORE_EMAIL}. If you have an order, include your order reference, but do not send payment credentials.", reply_markup=get_whatsapp_keyboard())


# ---------------------------------------------------------
# Text Message Handler (For Manual Donation Input)
# ---------------------------------------------------------

# ---------------------------------------------------------
# Manual Donation Checkout
# ---------------------------------------------------------

# ---------------------------------------------------------
# Callback Handler
# ---------------------------------------------------------
async def shop_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.message:
        return
    await query.answer()
    chat_id = query.message.chat_id
    data = query.data or ""
    if data in {"agree_terms", "back_to_categories", "view_cart", "checkout_telegram_stars", "checkout_paused"} or data.startswith("remove_cart_"):
        await context.bot.send_message(chat_id=chat_id, text=f"ATPL EDGE Catalog\n\n{CATALOG_NOTE}", reply_markup=get_shop_categories_keyboard())
    elif data == "terms_menu":
        await context.bot.send_message(chat_id=chat_id, text=TERMS_TEXT, reply_markup=get_shop_categories_keyboard())
    elif data == "socials_menu":
        await context.bot.send_message(chat_id=chat_id, text="Find ATPL EDGE on social media:", reply_markup=get_socials_keyboard())
    elif data == "suggestions_menu":
        await context.bot.send_message(chat_id=chat_id, text=f"For suggestions or book requests, email {STORE_EMAIL}.", reply_markup=get_whatsapp_keyboard())
    elif data == "donate_menu":
        await context.bot.send_message(chat_id=chat_id, text=await planner_caption(), reply_markup=support_markup())
    elif data == "view_orders":
        previous = [o for o in order_history.values() if o.get("user_id") == update.effective_user.id]
        await context.bot.send_message(chat_id=chat_id, text=history_label(previous), reply_markup=get_shop_categories_keyboard())
    elif data.startswith("cat_"):
        records = [(key, book) for key, book in BOOKS_DATABASE.items()
                   if book.get("category_id") == data and key not in LEGACY_CARD_ALIASES]
        # Available titles first, with Coming Soon and other unmapped cards after.
        records.sort(key=lambda row: row[0] in COMING_SOON_KEYS or row[0] not in PRICED_BOOK_KEYS)
        if not records:
            return
        prices = await PRICE_CATALOG.get() if any(key in PRICED_BOOK_KEYS for key, _ in records) else {}
        rows = []
        for key, book in records:
            if key in COMING_SOON_KEYS:
                label = "Coming Soon"
            elif key in PRICED_BOOK_KEYS:
                label = prices.get(key, "Current price unavailable")
            else:
                label = "Not listed yet"
            rows.append([InlineKeyboardButton(f"{book['title']} ({label})", callback_data=f"show_book_{key}")])
        rows.append([InlineKeyboardButton("Main menu", callback_data="back_to_categories")])
        await context.bot.send_message(chat_id=chat_id, text=f"{records[0][1]['category_name']}\n\nChoose a title. {CATALOG_NOTE}", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith(("show_book_", "buy_")):
        is_legacy = data.startswith("buy_")
        requested_key = data.removeprefix("buy_" if is_legacy else "show_book_")
        key = LEGACY_CARD_ALIASES.get(requested_key, requested_key)
        book = BOOKS_DATABASE.get(key)
        if not book:
            await context.bot.send_message(chat_id=chat_id, text="This catalog item is no longer available.")
            return
        if is_legacy:
            await context.bot.send_message(chat_id=chat_id, text=f"{book['title']}\n\n{book_availability_note(key)}", reply_markup=listing_markup(key))
            return
        caption = f"{book['category_name']}\n\n{book['title']}\n\n{book['details']}"
        if key in PRICED_BOOK_KEYS and key not in COMING_SOON_KEYS:
            prices = await PRICE_CATALOG.get()
            price = prices.get(key, "Current price unavailable")
            caption += f"\n\nCatalog price: {price}"
        caption += f"\n\n{book_availability_note(key)}"
        cover = book.get("cover_url")
        if cover:
            short_enough = len(caption.encode("utf-16-le")) // 2 <= 1024
            try:
                cover_caption = caption if short_enough else book['title']
                await context.bot.send_photo(chat_id=chat_id, photo=await catalog_photo_argument(cover),
                                             caption=cover_caption,
                                             reply_markup=listing_markup(key) if short_enough else None)
            except Exception as e:
                logger.warning("Catalog cover could not be shown for %s: %s", key, type(e).__name__)
            else:
                if short_enough:
                    return
        await context.bot.send_message(chat_id=chat_id, text=caption, reply_markup=listing_markup(key))




# ---------------------------------------------------------
# Payment Handlers
# ---------------------------------------------------------



async def pre_checkout_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Reject invoices started before the migration; do not create or accept a new payment.
    await update.pre_checkout_query.answer(ok=False, error_message="Checkout is no longer available in this bot. Open the book's Payhip page from /shop.")


async def successful_payment_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # An already-settled payment can be delivered after deployment. Keep a support record, never fulfil a new order here.
    message = update.message
    payment = message.successful_payment if message else None
    if not payment:
        return
    charge = payment.telegram_payment_charge_id
    if not any(record.get("charge_id") == charge for record in order_history.values()):
        order_key = f"LEGACY-{message.message_id}-{update.effective_user.id}"
        record = {"order_id": order_key, "user_id": update.effective_user.id, "charge_id": charge, "date": datetime.now().strftime("%Y-%m-%d"), "items": [], "status": "legacy_payment_needs_support"}
        order_history[order_key] = record
        save_order_backup(record)
    await message.reply_text("This is a payment notification from before checkout moved to Payhip. Use /paysupport for help with your receipt.")


# ---------------------------------------------------------
# File ID Extractor
# ---------------------------------------------------------
async def handle_incoming_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id != ADMIN_USER_ID:
        return

    message = update.message
    file_id = None
    file_type = "File/Media"

    if message.photo:
        file_id = message.photo[-1].file_id
        file_type = "Photo"
    elif message.document:
        file_id = message.document.file_id
        file_type = "Document"
    elif message.video:
        file_id = message.video.file_id
        file_type = "Video"

    if file_id:
        response_text = (
            f"📸 *FILE ID EXTRACTED*\n\n"
            f"Type: `{file_type}`\n\n"
            f"🆔 *File ID:*\n`{file_id}`\n\n"
            f"*(Use this ID as cover_url or file_url in database)*"
        )
        await message.reply_text(response_text, parse_mode="Markdown")

# ---------------------------------------------------------
# Main Application - Webhook Mode
# ---------------------------------------------------------
if __name__ == "__main__":
    request = HTTPXRequest(connect_timeout=30.0, read_timeout=30.0)
    application = (
        ApplicationBuilder()
        .token(TOKEN)
        .request(request)
        .post_init(post_init)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("shop", shop_command))
    application.add_handler(CommandHandler("cart", cart_command))
    application.add_handler(CommandHandler("orders", orders_history_command))
    application.add_handler(CommandHandler("sales", sales_report_command))
    application.add_handler(CommandHandler("socials", socials_command))
    application.add_handler(CommandHandler("donate", donate_command))
    application.add_handler(CommandHandler("terms", terms_command))
    application.add_handler(CommandHandler("help", help_command))
    
    application.add_handler(CommandHandler("paysupport", help_command))
    
    application.add_handler(CallbackQueryHandler(shop_callback))
    application.add_handler(PreCheckoutQueryHandler(pre_checkout_handler))
    application.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment_handler))
    
    application.add_handler(MessageHandler(filters.PHOTO | filters.Document.ALL | filters.VIDEO, handle_incoming_file))

    print("🤖 ATPL Edge Bot is running...")
    
    keep_alive()
    
    # الحل الوحيد الذي يعمل مع Python 3.14
    try:
        application.run_polling(allowed_updates=Update.ALL_TYPES)
    except Exception as exc:
        logger.exception("Telegram polling stopped (%s)", type(exc).__name__)
        raise SystemExit(1) from None

