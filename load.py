"""
Loads MIND-small into Recombee as a subset that fits the free plan.

News articles become items with a category, title, abstract, and publication date.
Clicks from train become views (AddDetailView). Dev is kept for evaluation.

News subset (up to --max-items):
  - the most-clicked news articles from the loaded users (this is what Recombee learns from)
  - COLD_START_ITEMS articles with no clicks, plus DEMO_STORY, for the cold-start demo

Example:
  python load.py --news MINDsmall_train/news.tsv MINDsmall_dev/news.tsv \
                 --behaviors MINDsmall_train/behaviors.tsv --max-users 2000 --dry-run

Resume after an error while uploading views (news are already loaded): add --skip-items.
Views already uploaded are ignored by Recombee (same user, news article, timestamp tuple).
"""
import argparse
from collections import Counter
from time import sleep

import pandas as pd
from recombee_api_client.api_requests import (
    AddDetailView,
    AddItemProperty,
    Batch,
    SetItemValues,
)
from recombee_api_client.exceptions import ResponseException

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
    "abstract": "string",
    "title_ro": "string",
    "published": "timestamp",
}
COLD_START_ITEMS = 500   # slots reserved for news articles without clicks
DEMO_STORY = "N24681"    # the Brexit article from the specific case study slide
CHUNK_SIZE = 1000        # requests per Batch; 10,000 resulted in 502 Bad Gateway
RETRIES = 4              # attempts for server errors (5xx)


def estimate_published(behaviors):
    """MIND does not provide publication dates, so the first time an article appeared in an impression is used."""
    rows = [(news_id, row.time)
            for row in behaviors.itertuples()
            for news_id, _ in parse_impressions(row.impressions)]
    shown = pd.DataFrame(rows, columns=["id", "time"])
    return shown.groupby("id")["time"].min().to_dict()


def clicks(behaviors):
    """Returns (user, news article, timestamp) for each click; history entries use the user's first impression time."""
    first_seen = behaviors.groupby("user_id")["time"].min()
    result = {}
    for row in behaviors.itertuples():
        for news_id in row.history.split():
            result.setdefault((row.user_id, news_id), first_seen[row.user_id])
        for news_id, clicked in parse_impressions(row.impressions):
            if clicked:  # ignored impressions (-0) are not sent; they are kept only for evaluation
                result.setdefault((row.user_id, news_id), row.time)
    return [(user, news_id, time) for (user, news_id), time in result.items()]


def choose_items(news, view_list, max_items):
    """Selects the news article IDs to load: the most-clicked articles, some without clicks, and the demo article."""
    click_counts = Counter(news_id for _, news_id, _ in view_list)
    most_clicked = {news_id for news_id, _ in click_counts.most_common(max_items - COLD_START_ITEMS)}
    unclicked = news.loc[~news["id"].isin(click_counts), "id"]
    return most_clicked | set(unclicked.head(COLD_START_ITEMS - 1)) | {DEMO_STORY}


def send(client, requests, label):
    """Sends requests in small batches and retries server errors (5xx) with delays."""
    sent, failed = 0, []
    for start in range(0, len(requests), CHUNK_SIZE):
        chunk = requests[start:start + CHUNK_SIZE]
        for attempt in range(RETRIES):
            try:
                responses = client.send(Batch(chunk))
                break
            except ResponseException as error:
                if error.status_code < 500 or attempt == RETRIES - 1:
                    raise
                wait = 2 ** attempt
                print(f"  {label}: error {error.status_code}, retrying in {wait}s")
                sleep(wait)
        failed += [r for r in responses if r["code"] >= 400 and r["code"] != 409]  # 409 = already exists
        sent += len(chunk)
        print(f"{label}: {sent}/{len(requests)}")
    if failed:
        print(f"  {len(failed)} failures, first: {failed[0]}")


def main():
    """Loads the selected MIND news articles and user interactions into Recombee."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--news", nargs="+", required=True, help="news.tsv files from train and dev")
    parser.add_argument("--behaviors", required=True, help="behaviors.tsv from train")
    parser.add_argument("--news-ro", help="news.tsv from xMIND/ron, optional")
    parser.add_argument("--max-users", type=int, default=5000, help="user subset")
    parser.add_argument("--max-items", type=int, default=18000,
                        help="news article limit; the Recombee free plan allows 20,000, leaving room for Guardian")
    parser.add_argument("--skip-items", action="store_true",
                        help="news articles are already loaded; send only views")
    parser.add_argument("--dry-run", action="store_true", help="count only, do not send anything")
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
        values = {
            "category": row.category,
            "subcategory": row.subcategory,
            "title": row.title,
            "abstract": row.abstract if isinstance(row.abstract, str) else "",
        }
        if row.id in title_ro:
            values["title_ro"] = title_ro[row.id]
        if row.id in published:
            values["published"] = int(published[row.id].timestamp())
        item_requests.append(SetItemValues(row.id, values, cascade_create=True))

    # only clicks on the selected news articles; otherwise cascade_create would also create the excluded articles in Recombee
    view_requests = [AddDetailView(user, news_id, timestamp=int(time.timestamp()), cascade_create=True)
                 for user, news_id, time in view_list if news_id in keep]

    print(f"{len(item_requests)} news articles, {len(users)} users, {len(view_requests)} views")
    if args.dry_run:
        return

    client = recombee_client()
    create_properties(client, [AddItemProperty(name, kind) for name, kind in ITEM_PROPERTIES.items()])
    if not args.skip_items:
        send(client, item_requests, "news")
    send(client, view_requests, "views")


if __name__ == "__main__":
    main()
