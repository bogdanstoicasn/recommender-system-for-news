"""Optional: fetches today's news from The Guardian and adds them to Recombee as new articles (without clicks).
Then shows which articles Recombee considers similar to them -> cold start for new articles.

Example:
  GUARDIAN_KEY=your_key python guardian.py --section sport --user U13740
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

# Guardian sections -> MIND categories; all others are assigned to "news"
SECTION_TO_CATEGORY = {
    "sport": "sports", "football": "sports", "business": "finance", "money": "finance",
    "food": "foodanddrink", "lifeandstyle": "lifestyle", "travel": "travel",
    "film": "movies", "music": "music", "tv-and-radio": "tv",
}


def fetch_latest(section, count):
    """Fetches the latest articles from the specified Guardian section."""
    query = urllib.parse.urlencode({"section": section, "order-by": "newest",
                                    "page-size": count, "api-key": os.environ["GUARDIAN_KEY"]})
    with urllib.request.urlopen(f"https://content.guardianapis.com/search?{query}", timeout=10) as response:
        return json.load(response)["response"]["results"]


def main():
    """Fetches new Guardian articles, adds them to Recombee, and displays similar recommendations."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--section", default="sport")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--user", required=True, help="the reader for whom similar articles are requested")
    args = parser.parse_args()
    client = recombee_client()

    for article in fetch_latest(args.section, args.count):
        item_id = ("G-" + article["id"].replace("/", "_"))[:100]  # Recombee IDs cannot contain '/'
        published = datetime.fromisoformat(article["webPublicationDate"].replace("Z", "+00:00"))
        client.send(SetItemValues(item_id, {
            "title": article["webTitle"],
            "category": SECTION_TO_CATEGORY.get(article["sectionId"], "news"),
            "published": int(published.timestamp()),
        }, cascade_create=True))
        show(f"New article: {article['webTitle']}", client.send(RecommendItemsToItem(
            item_id, args.user, 5, scenario="stiri-similare", return_properties=True)))


if __name__ == "__main__":
    main()
