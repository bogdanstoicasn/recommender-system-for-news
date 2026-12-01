"""Cod comun: citirea fisierelor MIND si conexiunea la Recombee."""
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
    # quoting=3: titlurile contin ghilimele care nu trebuie interpretate
    return pd.read_csv(path, sep="\t", header=None, names=NEWS_COLS, quoting=3)


def read_behaviors(path):
    behaviors = pd.read_csv(path, sep="\t", header=None, names=BEHAVIOR_COLS)
    behaviors["time"] = pd.to_datetime(behaviors["time"], format="%m/%d/%Y %I:%M:%S %p")
    behaviors["history"] = behaviors["history"].fillna("")
    return behaviors


def parse_impressions(impressions):
    """'N4-1 N34-0' -> [('N4', 1), ('N34', 0)]"""
    return [(token[:-2], int(token[-1])) for token in impressions.split()]


def recombee_client():
    return RecombeeClient(
        os.environ["RECOMBEE_DB"],
        os.environ["RECOMBEE_TOKEN"],
        region=Region[os.environ.get("RECOMBEE_REGION", "EU_WEST")],
    )


def create_properties(client, requests):
    """Creeaza proprietati; daca exista deja (409, rulare repetata) merge mai departe."""
    for request in requests:
        try:
            client.send(request)
        except ResponseException as error:
            if error.status_code != 409:
                raise


def simulated_now(text):
    """Datele MIND sunt din 2019, deci 'azi' e o data aleasa de noi."""
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def top_today_request(user_id, categories, now, count=10):
    """Cititor nou: cele mai citite stiri din ultimele 24h, din categoriile alese."""
    quoted = ", ".join(f'"{c}"' for c in categories)
    reql = (f"'category' in {{{quoted}}}"
            f" and 'published' >= {int((now - timedelta(days=1)).timestamp())}"
            f" and 'published' <= {int(now.timestamp())}")
    return RecommendItemsToUser(user_id, count, scenario="top-azi", cascade_create=True, return_properties=True,
                                logic=Logic(name="recombee:popular"), filter=reql)
