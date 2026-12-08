"""The 3 types of recommendations in SR Stiri, displayed in the terminal.

Example:
  python demo.py --user U13740 --item N24681 --categories sports news
"""
import argparse

from recombee_api_client.api_requests import RecommendItemsToItem, RecommendItemsToUser

from common import recombee_client, simulated_now, top_today_request


def show(title, response):
    """Displays the recommended news, including their category and title."""
    print(f"\n== {title} ==")
    for recomm in response["recomms"]:
        values = recomm.get("values", {})
        print(f"  {recomm['id']:8} [{values.get('category')}] {values.get('title_ro') or values.get('title')}")


def main():
    """Runs the three recommendation examples using the provided arguments."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", required=True, help="a user from the train dataset")
    parser.add_argument("--item", required=True, help="a news article, used for similar news")
    parser.add_argument("--categories", nargs="+", default=["news", "sports"], help="the new reader's selected categories")
    parser.add_argument("--now", default="2019-11-15", help="the data is from 2019, so 'today' is simulated")
    args = parser.parse_args()
    client = recombee_client()

    # 1. For you: uses the reader's history; Recombee combines collaborative and content-based filtering
    show("For you", client.send(RecommendItemsToUser(
        args.user, 10, scenario="pentru-tine", return_properties=True)))

    # 2. Similar news: recommends articles similar to the current article
    show("Similar news", client.send(RecommendItemsToItem(
        args.item, args.user, 5, scenario="stiri-similare", return_properties=True)))

    # 3. Top today: recommendations for a new reader with no history
    show("Top today (new reader)", client.send(top_today_request(
        "new-reader", args.categories, simulated_now(args.now))))


if __name__ == "__main__":
    main()
