"""SR Stiri demo site: login, category selection, and user-specific recommendations.

Login uses only a username (no password): this is a demo, not a public website.
The Recombee token stays on the server; the browser only sees the pages.

Running:
  export RECOMBEE_DB=... RECOMBEE_TOKEN=... RECOMBEE_REGION=EU_WEST
  flask --app app run        # then open http://127.0.0.1:5000
"""
import os
import re
from functools import cache

from flask import Flask, redirect, render_template_string, request, session, url_for
from jinja2 import DictLoader
from recombee_api_client.api_requests import (
    AddDetailView, AddUserProperty, GetItemValues, GetUserValues,
    RecommendItemsToItem, RecommendItemsToUser, SetUserValues)
from recombee_api_client.exceptions import ResponseException

from common import create_properties, read_news, recombee_client, simulated_now, top_today_request

CATEGORIES = {
    "news": "Stiri generale", "sports": "Sport", "finance": "Finante", "foodanddrink": "Mancare",
    "lifestyle": "Lifestyle", "travel": "Calatorii", "health": "Sanatate", "autos": "Auto",
    "entertainment": "Divertisment", "movies": "Filme", "music": "Muzica", "tv": "TV", "weather": "Vreme",
}
USERNAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")  # valid format ID Recombee
NOW = simulated_now(os.environ.get("SIM_NOW", "2019-11-15"))
NEWS_FILES = os.environ.get("NEWS_FILES", os.pathsep.join(
    ["data/MINDsmall_train/news.tsv", "data/MINDsmall_dev/news.tsv"])).split(os.pathsep)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET") or os.urandom(16)


@cache
def api():
    """Creates the Recombee client and registers user properties (only once)."""
    client = recombee_client()
    create_properties(client, [
        AddUserProperty("categories", "set"),
        *[AddUserProperty(f"clicks_{category}", "int") for category in CATEGORIES],
    ])
    return client


@cache
def local_news():
    """Maps news id -> {"abstract": ...}, read from the local MIND files. Display only: nothing goes to Recombee."""
    details = {}
    for path in NEWS_FILES:
        if not os.path.exists(path):
            continue
        for row in read_news(path).itertuples():
            # about 5% of the articles have no abstract: pandas gives NaN, which is not a string
            details.setdefault(row.id, {"abstract": row.abstract if isinstance(row.abstract, str) else ""})
    return details


def user_categories(user):
    """Returns the user's selected categories and initializes missing click counters.
    Returns None if the user does not exist in Recombee.
    """
    try:
        values = api().send(GetUserValues(user))
        missing = {
            f"clicks_{category}": 0
            for category in CATEGORIES
            if values.get(f"clicks_{category}") is None
        }
        if missing:
            api().send(SetUserValues(user, missing))
        return values.get("categories") or []
    except ResponseException as error:
        if error.status_code == 404:
            return None
        raise

def record_category_click(user, category):
    """Increments the user's click counter for the category of an opened article."""
    if category not in CATEGORIES:
        return

    prop = f"clicks_{category}"
    values = api().send(GetUserValues(user))
    clicks = values.get(prop) or 0
    api().send(SetUserValues(user, {prop: clicks + 1}))

def category_booster():
    """Builds Recombee rules that boost articles from categories the user clicks frequently."""
    rules = []
    for category in CATEGORIES:
        clicks = f'context_user["clicks_{category}"]'
        rules.append(
            f'if \'category\' == "{category}" then '
            f'(if {clicks} >= 5 then 2 '
            f'else (if {clicks} >= 3 then 1.7 '
            f'else (if {clicks} >= 1 then 1.4 else 1)))'
        )
    return " else ".join(rules) + " else 1"

def diversify_recommendations(recomms, limit=10, max_per_category=3):
    """Selects recommendations while limiting each category to a maximum number of articles.
    Fills remaining positions with deferred recommendations if necessary.
    """
    selected = []
    deferred = []
    counts = {}

    for recomm in recomms:
        category = recomm.get("values", {}).get("category")

        if counts.get(category, 0) < max_per_category:
            selected.append(recomm)
            counts[category] = counts.get(category, 0) + 1
        else:
            deferred.append(recomm)

        if len(selected) == limit:
            return selected

    # If there aren't enough different categories, fill remaining places.
    for recomm in deferred:
        selected.append(recomm)
        if len(selected) == limit:
            break

    return selected


app.jinja_loader = DictLoader({
    "base.html": """<!doctype html>
<html lang="ro"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SR Stiri</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:860px;margin:0 auto;padding:24px;background:#F5F4F0;color:#1B1F24}
 header{display:flex;justify-content:space-between;align-items:center;border-bottom:3px solid #1B1F24;margin-bottom:24px}
 h1{font-family:Georgia,serif} a{color:#1F5F8B}
 .card{background:#fff;border:1px solid #DDD9CF;border-radius:10px;padding:12px 16px;margin:8px 0}
 .card a{font-weight:600;text-decoration:none} .card a:hover{text-decoration:underline}
 .cat{font-size:13px;color:#A3352A;text-transform:uppercase;letter-spacing:1px}
 .abs{margin:6px 0 0;color:#4A4F57;font-size:14px}
 button{background:#1B1F24;color:#fff;border:0;border-radius:8px;padding:10px 18px;font-size:16px;cursor:pointer}
 .error{color:#A3352A}
</style></head><body>
<header><h1><a href="{{ url_for('home') }}" style="color:inherit;text-decoration:none">SR Stiri</a></h1>
{% if session.user %}<p>{{ session.user }} · <a href="{{ url_for('onboarding') }}">Categorii</a> · <a href="{{ url_for('logout') }}">Iesire</a></p>{% endif %}</header>
{% block body %}{% endblock %}
</body></html>""",
    "list.html": """{% for r in recomms %}<div class="card"><div class="cat">{{ labels.get(r['values'].get('category'), r['values'].get('category')) }}</div>
<a href="{{ url_for('story', item_id=r['id']) }}">{{ r['values'].get('title_ro') or r['values'].get('title') }}</a>
{% set abstract = details.get(r['id'], {}).get('abstract', '') %}{% if abstract %}<p class="abs">{{ abstract[:150] }}{% if abstract|length > 150 %}...{% endif %}</p>{% endif %}</div>
{% else %}<p>Nimic de recomandat inca.</p>{% endfor %}""",
    "login.html": """{% extends "base.html" %}{% block body %}
<h2>Intra in cont</h2>
<form method="post"><label for="u">Nume utilizator</label><br>
<input id="u" name="username" required pattern="[A-Za-z0-9_-]{1,40}" autofocus>
<button>Intra</button></form>
{% if error %}<p class="error" role="alert">{{ error }}</p>{% endif %}
<p>Nume nou = cont nou. Poti intra si ca un cititor din MIND, de ex. U13740.</p>{% endblock %}""",
    "onboarding.html": """{% extends "base.html" %}{% block body %}
<h2>Ce te intereseaza?</h2><form method="post"><fieldset><legend>Alege 2-3 categorii</legend>
{% for key, label in labels.items() %}<label><input type="checkbox" name="categories" value="{{ key }}"{% if key in selected %} checked{% endif %}> {{ label }}</label><br>{% endfor %}
</fieldset>{% if error %}<p class="error" role="alert">{{ error }}</p>{% endif %}<button>Gata</button></form>{% endblock %}""",
    "home.html": """{% extends "base.html" %}{% block body %}
<h2>Top azi in categoriile tale</h2>{% with recomms=top %}{% include "list.html" %}{% endwith %}
<h2>Pentru tine</h2>{% with recomms=personal %}{% include "list.html" %}{% endwith %}{% endblock %}""",
    "story.html": """{% extends "base.html" %}{% block body %}
<div class="cat">{{ labels.get(item.get('category'), item.get('category')) }}</div>
<h2>{{ item.get('title_ro') or item.get('title') }}</h2>
{% if abstract %}<p>{{ abstract }}</p>{% endif %}
<p><a href="{{ url_for('home') }}">Inapoi</a> · click-ul a fost trimis in Recombee</p>
<h2>Stiri similare</h2>{% with recomms=similar %}{% include "list.html" %}{% endwith %}{% endblock %}""",
})


@app.route("/login", methods=["GET", "POST"])
def login():
    """Handles login and validates the username before saving it in the session."""
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        if USERNAME.match(username):
            session["user"] = username
            return redirect(url_for("home"))
        error = "Doar litere, cifre, - si _, maximum 40 de caractere."
    return render_template_string('{% include "login.html" %}', error=error)


@app.route("/logout")
def logout():
    """Ends the current session and redirects the user to the login page."""
    session.clear()
    return redirect(url_for("login"))


@app.route("/onboarding", methods=["GET", "POST"])
def onboarding():
    """Displays the category selection page and saves the user's chosen interests."""
    if "user" not in session:
        return redirect(url_for("login"))
    error = None
    if request.method == "POST":
        chosen = [c for c in request.form.getlist("categories") if c in CATEGORIES]  # known values
        if chosen:
            api().send(SetUserValues(session["user"], {"categories": chosen}, cascade_create=True))
            return redirect(url_for("home"))
        error = "Alege cel putin o categorie."
    selected = user_categories(session["user"]) or []  # choices in the moment
    return render_template_string('{% include "onboarding.html" %}', labels=CATEGORIES, error=error, selected=selected)


@app.route("/")
def home():
    """Displays personalized recommendations and the top articles from selected categories."""
    if "user" not in session:
        return redirect(url_for("login"))

    user = session["user"]
    categories = user_categories(user)

    if categories is None:
        return redirect(url_for("onboarding"))

    top = api().send(top_today_request(user, categories or list(CATEGORIES), NOW))

    personal = api().send(RecommendItemsToUser(
        user, 50,
        scenario="pentru-tine",
        booster=category_booster(),
        return_properties=True
    ))

    personal = diversify_recommendations(personal["recomms"], limit=10, max_per_category=3)

    return render_template_string('{% include "home.html" %}', labels=CATEGORIES, details=local_news(),
                                  top=top["recomms"], personal=personal)

@app.route("/stire/<item_id>")
def story(item_id):
    """Displays an article, records the user's click and recommends similar articles."""
    if "user" not in session:
        return redirect(url_for("login"))
    user = session["user"]
    item = api().send(GetItemValues(item_id))
    api().send(AddDetailView(user, item_id, cascade_create=True))  # click -> Recombee learns
    record_category_click(user, item.get("category"))
    similar = api().send(RecommendItemsToItem(item_id, user, 5, scenario="stiri-similare", return_properties=True))
    details = local_news()
    return render_template_string('{% include "story.html" %}', labels=CATEGORIES, item=item,
                                  similar=similar["recomms"], details=details,
                                  abstract=details.get(item_id, {}).get("abstract", ""))


if __name__ == "__main__":
    app.run()
