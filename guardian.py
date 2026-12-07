"""Optional: aduce stiri de azi din Guardian si le adauga in Recombee ca stiri noi (fara click-uri).
Apoi arata ce stiri considera Recombee asemanatoare cu ele -> cold start pentru stiri noi.

Exemplu:
  GUARDIAN_KEY=cheia_ta python guardian.py --section sport --user U13740
"""
import argparse
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime

from recombee_api_client.api_requests import RecommendItemsToItem, SetItemValues

from common import recombee_client
from demo import show

# sectiunile Guardian -> categoriile din MIND; restul devin "news"
SECTION_TO_CATEGORY = {
    "sport": "sports", "football": "sports", "business": "finance", "money": "finance",
    "food": "foodanddrink", "lifeandstyle": "lifestyle", "travel": "travel",
    "film": "movies", "music": "music", "tv-and-radio": "tv",
}


def fetch_latest(section, count):
    query = urllib.parse.urlencode({"section": section, "order-by": "newest",
                                    "page-size": count, "api-key": os.environ["GUARDIAN_KEY"]})
    with urllib.request.urlopen(f"https://content.guardianapis.com/search?{query}", timeout=10) as response:
        return json.load(response)["response"]["results"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--section", default="sport")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--user", required=True, help="cititorul pentru care cerem stirile similare")
    args = parser.parse_args()
    client = recombee_client()

    for article in fetch_latest(args.section, args.count):
        item_id = ("G-" + article["id"].replace("/", "_"))[:100]  # ID-urile Recombee nu accepta '/'
        published = datetime.fromisoformat(article["webPublicationDate"].replace("Z", "+00:00"))
        client.send(SetItemValues(item_id, {
            "title": article["webTitle"],
            "category": SECTION_TO_CATEGORY.get(article["sectionId"], "news"),
            "published": int(published.timestamp()),
        }, cascade_create=True))
        show(f"Stire noua: {article['webTitle']}", client.send(RecommendItemsToItem(
            item_id, args.user, 5, scenario="stiri-similare", return_properties=True)))


if __name__ == "__main__":
    main()
