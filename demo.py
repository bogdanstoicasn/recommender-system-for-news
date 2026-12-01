"""Cele 3 tipuri de recomandari din SR Stiri, in terminal.

Exemplu:
  python demo.py --user U13740 --item N24681 --categories sports news
"""
import argparse

from recombee_api_client.api_requests import RecommendItemsToItem, RecommendItemsToUser

from common import recombee_client, simulated_now, top_today_request


def show(title, response):
    print(f"\n== {title} ==")
    for recomm in response["recomms"]:
        values = recomm.get("values", {})
        print(f"  {recomm['id']:8} [{values.get('category')}] {values.get('title_ro') or values.get('title')}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", required=True, help="un utilizator din train")
    parser.add_argument("--item", required=True, help="o stire, pentru Stiri similare")
    parser.add_argument("--categories", nargs="+", default=["news", "sports"], help="categoriile cititorului nou")
    parser.add_argument("--now", default="2019-11-15", help="datele sunt din 2019, deci 'azi' e simulat")
    args = parser.parse_args()
    client = recombee_client()

    # 1. Pentru tine: istoricul cititorului; Recombee combina colaborativ + continut
    show("Pentru tine", client.send(RecommendItemsToUser(
        args.user, 10, scenario="pentru-tine", return_properties=True)))

    # 2. Stiri similare: stiri apropiate de articolul curent
    show("Stiri similare", client.send(RecommendItemsToItem(
        args.item, args.user, 5, scenario="stiri-similare", return_properties=True)))

    # 3. Top azi: cititor nou, fara istoric
    show("Top azi (cititor nou)", client.send(top_today_request(
        "cititor-nou", args.categories, simulated_now(args.now))))


if __name__ == "__main__":
    main()
