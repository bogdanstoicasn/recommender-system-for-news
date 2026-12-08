"""Shared code: reading MIND files and connecting to Recombee."""
import os
from datetime import datetime, timedelta, timezone

import pandas as pd
from recombee_api_client.api_client import RecombeeClient, Region
from recombee_api_client.api_requests import RecommendItemsToUser
from recombee_api_client.exceptions import ResponseException
from recombee_api_client.inputs.logic import Logic

NEWS_COLS = ["id", "category", "subcategory", "title", "abstract", "url", "title_entities", "abstract_entities"]
BEHAVIOR_COLS = ["impression_id", "user_id", "time", "history", "impressions"]


def read_news(path):
    """Reads a MIND news file and assigns column names."""
    # quoting=3: titles contain quotation marks that should not be interpreted
    return pd.read_csv(path, sep="\t", header=None, names=NEWS_COLS, quoting=3)


def read_behaviors(path):
    """Reads a MIND behavior file and processes its time and history columns."""
    behaviors = pd.read_csv(path, sep="\t", header=None, names=BEHAVIOR_COLS)
    behaviors["time"] = pd.to_datetime(behaviors["time"], format="%m/%d/%Y %I:%M:%S %p")
    behaviors["history"] = behaviors["history"].fillna("")
    return behaviors


def parse_impressions(impressions):
    """Converts impression strings into (news_id, click) pairs, e.g. 'N4-1 N34-0' -> [('N4', 1), ('N34', 0)]."""
    return [(token[:-2], int(token[-1])) for token in impressions.split()]


def recombee_client():
    """Creates a Recombee client using the connection settings from environment variables."""
    return RecombeeClient(
        os.environ["RECOMBEE_DB"],
        os.environ["RECOMBEE_TOKEN"],
        region=Region[os.environ.get("RECOMBEE_REGION", "EU_WEST")],
    )


def create_properties(client, requests):
    """Creates properties and ignores error 409 if they already exist."""
    for request in requests:
        try:
            client.send(request)
        except ResponseException as error:
            if error.status_code != 409:
                raise


def simulated_now(text):
    """Sets a simulated current date because the MIND dataset contains data from 2019."""
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def top_today_request(user_id, categories, now, count=10):
    """Builds a request for the most popular news from the selected categories in the last 24 hours."""
    quoted = ", ".join(f'"{c}"' for c in categories)
    reql = (f"'category' in {{{quoted}}}"
            f" and 'published' >= {int((now - timedelta(days=1)).timestamp())}"
            f" and 'published' <= {int(now.timestamp())}")
    return RecommendItemsToUser(user_id, count, scenario="top-azi", cascade_create=True, return_properties=True,
                                logic=Logic(name="recombee:popular"), filter=reql)
