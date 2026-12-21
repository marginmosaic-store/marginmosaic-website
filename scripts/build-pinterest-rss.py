#!/usr/bin/env python3
"""Build branded 2:3 Pinterest cards and an RSS 2.0 feed from the site sitemap."""
from __future__ import annotations

import os
import re
import textwrap
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SITE_BASE = "https://marginmosaic-store.github.io/marginmosaic-website/"
SITEMAP = ROOT / "sitemap.xml"
OUTPUT_DIR = ROOT / "pinterest-pins"
FEED_PATH = ROOT / "pinterest-rss.xml"
WIDTH, HEIGHT = 1000, 1500
NAVY = (16, 36, 62)
BLUE = (54, 120, 216)
PALE = (234, 242, 255)
INK = (23, 38, 58)
MUTED = (91, 109, 132)
WHITE = (255, 255, 255)


class PageMeta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_title = False
        self.title_parts = []
        self.description = ""
        self.h1_parts = []
        self.in_h1 = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "title":
            self.in_title = True
        elif tag.lower() == "h1":
            self.in_h1 = True
        elif tag.lower() == "meta" and attrs.get("name", "").lower() == "description":
            self.description = attrs.get("content", "").strip()

    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self.in_title = False
        elif tag.lower() == "h1":
            self.in_h1 = False

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data.strip())
        if self.in_h1:
            self.h1_parts.append(data.strip())

    @property
    def title(self):
        title = " ".join(part for part in self.title_parts if part).strip()
        title = re.sub(r"\s*\|\s*MARGINMOSAIC\s*$", "", title, flags=re.I)
        return title or "Seller tools and business guides"

    @property
    def heading(self):
        return " ".join(part for part in self.h1_parts if part).strip() or self.title


def font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def wrap_to_width(draw, text, fnt, max_width):
    words = re.sub(r"\s+", " ", text).split()
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=fnt)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_pin(title: str, description: str, category: str, out_path: Path):
    img = Image.new("RGB", (WIDTH, HEIGHT), (248, 250, 253))
    draw = ImageDraw.Draw(img)

    # Soft blue glow and geometric shapes keep the cards readable and on-brand.
    draw.ellipse((650, -180, 1220, 390), fill=(225, 237, 255))
    draw.ellipse((-260, 1090, 440, 1790), fill=(231, 240, 253))
    draw.rounded_rectangle((58, 58, 942, 1442), radius=42, fill=WHITE, outline=(224, 233, 245), width=3)
    draw.rounded_rectangle((104, 108, 896, 119), radius=5, fill=BLUE)

    brand_font = font(32, True)
    small_font = font(23, True)
    title_font = font(64, True)
    body_font = font(29, False)
    cta_font = font(28, True)
    foot_font = font(22, False)

    draw.text((110, 170), "MARGINMOSAIC", font=brand_font, fill=NAVY)
    category_label = category.upper()
    draw.rounded_rectangle((110, 255, 540, 316), radius=30, fill=PALE)
    draw.text((134, 270), category_label[:28], font=small_font, fill=BLUE)

    max_title_width = 760
    title_lines = wrap_to_width(draw, title, title_font, max_title_width)
    if len(title_lines) > 6:
        title_font = font(54, True)
        title_lines = wrap_to_width(draw, title, title_font, max_title_width)
    y = 390
    line_height = 82 if title_font.size >= 60 else 72
    for line in title_lines[:7]:
        draw.text((110, y), line, font=title_font, fill=NAVY)
        y += line_height

    y += 36
    description_lines = wrap_to_width(draw, description or "Practical tools and clear guidance for online sellers.", body_font, 740)
    for line in description_lines[:5]:
        draw.text((112, y), line, font=body_font, fill=MUTED)
        y += 47

    # Decorative calculator-like card.
    card_top = 1030
    draw.rounded_rectangle((110, card_top, 890, 1235), radius=28, fill=(242, 247, 255), outline=(218, 230, 247), width=2)
    draw.text((150, card_top + 34), "MAKE THE NUMBERS CLEAR.", font=small_font, fill=BLUE)
    draw.text((150, card_top + 91), "Know your costs. Protect your profit.", font=font(28, True), fill=INK)

    draw.rounded_rectangle((110, 1280, 890, 1360), radius=40, fill=BLUE)
    draw.text((150, 1302), "Explore free seller resources  →", font=cta_font, fill=WHITE)
    draw.text((110, 1390), "See the whole picture. Keep the real profit.", font=foot_font, fill=MUTED)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)


def main():
    if not SITEMAP.exists():
        raise SystemExit("sitemap.xml was not found")

    sitemap = ET.parse(SITEMAP).getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    entries = []
    for node in sitemap.findall("sm:url", ns):
        loc = (node.findtext("sm:loc", default="", namespaces=ns) or "").strip()
        if not loc.startswith(SITE_BASE):
            continue
        relative = loc[len(SITE_BASE):].strip("/")
        local_file = ROOT / relative / "index.html" if relative else ROOT / "index.html"
        if not local_file.exists():
            continue
        parser = PageMeta()
        parser.feed(local_file.read_text(encoding="utf-8", errors="replace"))
        title = parser.heading or parser.title
        description = parser.description or "Practical seller tools and guides to understand costs, pricing and real profit."
        category = "FREE SELLER TOOL" if "/tools/" in loc else ("SELLER GUIDE" if "/guides/" in loc else "SELLER RESOURCES")
        slug = relative.replace("/", "-") or "home"
        image_path = OUTPUT_DIR / f"{slug}.png"
        draw_pin(title, description, category, image_path)
        lastmod_text = (node.findtext("sm:lastmod", default="", namespaces=ns) or "").strip()
        try:
            modified = datetime.fromisoformat(lastmod_text.replace("Z", "+00:00"))
            if modified.tzinfo is None:
                modified = modified.replace(tzinfo=timezone.utc)
        except ValueError:
            modified = datetime.now(timezone.utc)
        entries.append((modified, loc, title, description, image_path, slug))

    # Fresh creative angles for high-intent existing pages.
    # Each item uses a unique UTM-tagged destination so Pinterest/GA4 can show
    # which Pin generated a visit. No new website pages are created.
    bonus_pins = [
        {
            "slug": "pin-meesho-returns-rto",
            "path": "guides/calculate-profit-on-meesho/",
            "title": "Meesho Profit After Returns & RTO",
            "description": "Your profit estimate changes when orders return. Count product cost, fulfilment, return shipping and stock recovery using your own order history.",
            "category": "MEESHO SELLER PROFIT",
        },
        {
            "slug": "pin-pricing-cost-checklist",
            "path": "tools/selling-price-calculator/",
            "title": "5 Costs to Check Before Pricing a Product",
            "description": "Check product cost, marketplace fees, fulfilment, packaging and ads before choosing your price. Test your break-even and target margin.",
            "category": "PRODUCT PRICING CHECKLIST",
        },
        {
            "slug": "pin-sales-not-profit-tracker",
            "path": "guides/seller-profit-tracker/",
            "title": "Sales Are Not Profit: Track Every Order Cost",
            "description": "Track product costs, sales, refunds, inventory and monthly expenses to understand what your online store actually earns.",
            "category": "SELLER PROFIT TRACKING",
        },
    ]
    bonus_modified = datetime.now(timezone.utc)
    for bonus in bonus_pins:
        source_url = SITE_BASE + bonus["path"]
        image_path = OUTPUT_DIR / f"{bonus['slug']}.png"
        draw_pin(bonus["title"], bonus["description"], bonus["category"], image_path)
        target_url = (
            source_url
            + "?utm_source=pinterest&utm_medium=organic"
            + "&utm_campaign=marginmosaic_pinterest"
            + f"&utm_content={bonus['slug']}"
        )
        entries.append((
            bonus_modified,
            target_url,
            bonus["title"],
            bonus["description"],
            image_path,
            bonus["slug"],
        ))

    # Extra original campaign creatives for Metricool's scheduled Pinterest
    # posts. These images are published as Pins through Metricool, not added
    # to the RSS feed, so the same creative is never auto-published twice.
    campaign_cards = [
        ("campaign-seller-profit-kit", "A Seller Profit Tracker That Covers More Than Sales",
         "11 editable tabs for product costs, orders, returns, inventory, expenses, pricing and monthly profit. See what is included in the Seller Profit Kit.",
         "SELLER PROFIT KIT"),
        ("campaign-meesho-profit-calculator", "Meesho Profit Calculator: Count Returns & RTO",
         "Estimate profit after product cost, packaging, fulfilment, customer returns and RTO. Enter your own order history in the free calculator.",
         "MEESHO PROFIT CALCULATOR"),
        ("campaign-break-even-price", "Find Your Break-Even Selling Price Before Listing",
         "Test break-even, target profit and target margin using your product cost and current marketplace fee assumptions. Use the free pricing calculator.",
         "PRODUCT PRICING TOOL"),
        ("campaign-amazon-profit", "Amazon Seller Profit per Unit: What to Subtract",
         "Use your own Amazon fee preview, product cost, fulfilment, ads and returns to estimate the amount left from each sale.",
         "AMAZON SELLER GUIDE"),
    ]
    for slug, title, description, category in campaign_cards:
        draw_pin(title, description, category, OUTPUT_DIR / f"{slug}.png")

    entries.sort(key=lambda item: item[0])
    rss = ET.Element("rss", {"version": "2.0", "xmlns:media": "http://search.yahoo.com/mrss/"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "MARGINMOSAIC Seller Resources"
    ET.SubElement(channel, "link").text = SITE_BASE
    ET.SubElement(channel, "description").text = "Practical seller tools, profit calculators and guides from MARGINMOSAIC."
    ET.SubElement(channel, "language").text = "en"
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))

    for modified, loc, title, description, image_path, slug in entries:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = title[:100]
        ET.SubElement(item, "link").text = loc
        ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = loc
        ET.SubElement(item, "description").text = description[:700]
        ET.SubElement(item, "pubDate").text = format_datetime(modified.astimezone(timezone.utc))
        image_url = SITE_BASE + f"pinterest-pins/{image_path.name}"
        ET.SubElement(item, "enclosure", {"url": image_url, "type": "image/png", "length": str(image_path.stat().st_size)})
        ET.SubElement(item, "{http://search.yahoo.com/mrss/}content", {"url": image_url, "type": "image/png", "medium": "image"})

    tree = ET.ElementTree(rss)
    ET.indent(tree, space="  ")
    tree.write(FEED_PATH, encoding="utf-8", xml_declaration=True)
    print(f"Generated {len(entries)} Pinterest RSS items and {len(entries)} branded PNG cards.")


if __name__ == "__main__":
    main()
