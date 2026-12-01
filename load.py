"""Incarca MIND-small in Recombee, ca subset care incape in planul gratuit.

Stirile devin items cu categorie, titlu si data publicarii.
Click-urile din train devin vizualizari (AddDetailView). Dev ramane pentru evaluare.

Subsetul de stiri (cel mult --max-items):
  - cele mai clicuite stiri din utilizatorii incarcati (de aici invata Recombee)
  - COLD_START_ITEMS stiri fara niciun click, plus DEMO_STORY, pentru demo-ul de cold start

Exemplu:
  python load.py --news MINDsmall_train/news.tsv MINDsmall_dev/news.tsv \
                 --behaviors MINDsmall_train/behaviors.tsv --max-users 5000 --dry-run
"""
import argparse
from collections import Counter

import pandas as pd
from recombee_api_client.api_requests import (
    AddDetailView,
    AddItemProperty,
    Batch,
    SetItemValues,
)

from common import (
    create_properties,
    parse_impressions,
    read_behaviors,
    read_news,
    recombee_client,
)

ITEM_PROPERTIES = {
    "category": "string",
    "subcategory": "string",
    "title": "string",
    "title_ro": "string",
    "published": "timestamp",
}
COLD_START_ITEMS = 500   # locuri rezervate pentru stiri fara click-uri
DEMO_STORY = "N24681"    # stirea cu Brexit din slide-ul cu cazul concret


def estimate_published(behaviors):
    """MIND nu are data publicarii: folosim prima afisare a stirii in log."""
    rows = [(news_id, row.time)
            for row in behaviors.itertuples()
            for news_id, _ in parse_impressions(row.impressions)]
    shown = pd.DataFrame(rows, columns=["id", "time"])
    return shown.groupby("id")["time"].min().to_dict()


def clicks(behaviors):
    """(user, stire, timp) pentru fiecare click; istoricul primeste ora primei afisari a utilizatorului."""
    first_seen = behaviors.groupby("user_id")["time"].min()
    result = {}
    for row in behaviors.itertuples():
        for news_id in row.history.split():
            result.setdefault((row.user_id, news_id), first_seen[row.user_id])
        for news_id, clicked in parse_impressions(row.impressions):
            if clicked:  # afisarile ignorate (-0) nu se trimit: raman doar pentru evaluare
                result.setdefault((row.user_id, news_id), row.time)
    return [(user, news_id, time) for (user, news_id), time in result.items()]


def choose_items(news, view_list, max_items):
    """ID-urile stirilor de incarcat: cele mai clicuite + cateva fara click-uri + stirea demo."""
    click_counts = Counter(news_id for _, news_id, _ in view_list)
    most_clicked = {news_id for news_id, _ in click_counts.most_common(max_items - COLD_START_ITEMS)}
    unclicked = news.loc[~news["id"].isin(click_counts), "id"]
    return most_clicked | set(unclicked.head(COLD_START_ITEMS - 1)) | {DEMO_STORY}


def send(client, requests, label):
    # clientul Recombee imparte singur un Batch mare in bucati de 10.000
    responses = client.send(Batch(requests))
    failed = [r for r in responses if r["code"] >= 400 and r["code"] != 409]
    print(f"{label}: {len(requests) - len(failed)}/{len(requests)} trimise cu succes")
    if failed:
        print(f"  primul esec: {failed[0]}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--news", nargs="+", required=True, help="news.tsv din train si dev")
    parser.add_argument("--behaviors", required=True, help="behaviors.tsv din train")
    parser.add_argument("--news-ro", help="news.tsv din xMIND/ron, optional")
    parser.add_argument("--max-users", type=int, default=5000, help="subset de utilizatori")
    parser.add_argument("--max-items", type=int, default=18000,
                        help="limita de stiri; planul gratuit Recombee are 20.000, restul e loc pentru Guardian")
    parser.add_argument("--dry-run", action="store_true", help="doar numara, nu trimite nimic")
    args = parser.parse_args()

    news = pd.concat([read_news(p) for p in args.news]).drop_duplicates("id")
    behaviors = read_behaviors(args.behaviors)
    users = behaviors["user_id"].drop_duplicates().head(args.max_users)
    train = behaviors[behaviors["user_id"].isin(users)]

    title_ro = {}
    if args.news_ro:
        ro = pd.read_csv(args.news_ro, sep="\t", quoting=3, dtype=str)
        title_ro = dict(zip(ro["nid"], ro["title"]))
    published = estimate_published(behaviors)

    view_list = clicks(train)
    keep = choose_items(news, view_list, args.max_items)
    news = news[news["id"].isin(keep)]

    item_requests = []
    for row in news.itertuples():
        values = {"category": row.category, "subcategory": row.subcategory, "title": row.title}
        if row.id in title_ro:
            values["title_ro"] = title_ro[row.id]
        if row.id in published:
            values["published"] = int(published[row.id].timestamp())
        item_requests.append(SetItemValues(row.id, values, cascade_create=True))
    # doar click-urile pe stirile pastrate; altfel cascade_create ar crea in Recombee si stirile lasate deoparte
    view_requests = [AddDetailView(user, news_id, timestamp=int(time.timestamp()), cascade_create=True)
                     for user, news_id, time in view_list if news_id in keep]

    print(f"{len(item_requests)} stiri, {len(users)} utilizatori, {len(view_requests)} vizualizari")
    if args.dry_run:
        return

    client = recombee_client()
    create_properties(client, [AddItemProperty(name, kind) for name, kind in ITEM_PROPERTIES.items()])
    send(client, item_requests, "stiri")
    send(client, view_requests, "vizualizari")


if __name__ == "__main__":
    main()