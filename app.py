"""Site demo SR Stiri: login, alegerea categoriilor, recomandari per utilizator.

Login doar cu nume (fara parola): e un demo, nu un site public.
Tokenul Recombee ramane pe server; browserul vede doar paginile.

Rulare:
  export RECOMBEE_DB=... RECOMBEE_TOKEN=... RECOMBEE_REGION=EU_WEST
  flask --app app run        # apoi deschide http://127.0.0.1:5000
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

from common import create_properties, recombee_client, simulated_now, top_today_request

CATEGORIES = {
    "news": "Stiri generale", "sports": "Sport", "finance": "Finante", "foodanddrink": "Mancare",
    "lifestyle": "Lifestyle", "travel": "Calatorii", "health": "Sanatate", "autos": "Auto",
    "entertainment": "Divertisment", "movies": "Filme", "music": "Muzica", "tv": "TV", "weather": "Vreme",
}
USERNAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")  # si format valid de ID in Recombee
NOW = simulated_now(os.environ.get("SIM_NOW", "2019-11-15"))

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET") or os.urandom(16)


@cache
def api():
    client = recombee_client()
    create_properties(client, [AddUserProperty("categories", "set")])
    return client


def user_categories(user):
    """None = utilizator necunoscut in Recombee (trebuie onboarding)."""
    try:
        return api().send(GetUserValues(user)).get("categories") or []
    except ResponseException as error:
        if error.status_code == 404:
            return None
        raise


app.jinja_loader = DictLoader({
    "base.html": """<!doctype html>
<html lang="ro"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SR Stiri</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:860px;margin:0 auto;padding:24px;background:#F5F4F0;color:#1B1F24}
 header{display:flex;justify-content:space-between;align-items:center;border-bottom:3px solid #1B1F24;margin-bottom:24px}
 h1{font-family:Georgia,serif} a{color:#1F5F8B}
 .card{background:#fff;border:1px solid #DDD9CF;border-radius:10px;padding:12px 16px;margin:8px 0}
 .cat{font-size:13px;color:#A3352A;text-transform:uppercase;letter-spacing:1px}
 button{background:#1B1F24;color:#fff;border:0;border-radius:8px;padding:10px 18px;font-size:16px;cursor:pointer}
 .error{color:#A3352A}
</style></head><body>
<header><h1><a href="{{ url_for('home') }}" style="color:inherit;text-decoration:none">SR Stiri</a></h1>
{% if session.user %}<p>{{ session.user }} · <a href="{{ url_for('logout') }}">Iesire</a></p>{% endif %}</header>
{% block body %}{% endblock %}
</body></html>""",
    "list.html": """{% for r in recomms %}<div class="card"><div class="cat">{{ labels.get(r['values'].get('category'), r['values'].get('category')) }}</div>
<a href="{{ url_for('story', item_id=r['id']) }}">{{ r['values'].get('title_ro') or r['values'].get('title') }}</a></div>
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
{% for key, label in labels.items() %}<label><input type="checkbox" name="categories" value="{{ key }}"> {{ label }}</label><br>{% endfor %}
</fieldset>{% if error %}<p class="error" role="alert">{{ error }}</p>{% endif %}<button>Gata</button></form>{% endblock %}""",
    "home.html": """{% extends "base.html" %}{% block body %}
<h2>Top azi in categoriile tale</h2>{% with recomms=top %}{% include "list.html" %}{% endwith %}
<h2>Pentru tine</h2>{% with recomms=personal %}{% include "list.html" %}{% endwith %}{% endblock %}""",
    "story.html": """{% extends "base.html" %}{% block body %}
<div class="cat">{{ labels.get(item.get('category'), item.get('category')) }}</div>
<h2>{{ item.get('title_ro') or item.get('title') }}</h2>
<p><a href="{{ url_for('home') }}">Inapoi</a> · click-ul a fost trimis in Recombee</p>
<h2>Stiri similare</h2>{% with recomms=similar %}{% include "list.html" %}{% endwith %}{% endblock %}""",
})


@app.route("/login", methods=["GET", "POST"])
def login():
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
    session.clear()
    return redirect(url_for("login"))


@app.route("/onboarding", methods=["GET", "POST"])
def onboarding():
    if "user" not in session:
        return redirect(url_for("login"))
    error = None
    if request.method == "POST":
        chosen = [c for c in request.form.getlist("categories") if c in CATEGORIES]  # doar valori cunoscute
        if chosen:
            api().send(SetUserValues(session["user"], {"categories": chosen}, cascade_create=True))
            return redirect(url_for("home"))
        error = "Alege cel putin o categorie."
    return render_template_string('{% include "onboarding.html" %}', labels=CATEGORIES, error=error)


@app.route("/")
def home():
    if "user" not in session:
        return redirect(url_for("login"))
    user = session["user"]
    categories = user_categories(user)
    if categories is None:
        return redirect(url_for("onboarding"))
    top = api().send(top_today_request(user, categories or list(CATEGORIES), NOW))
    personal = api().send(RecommendItemsToUser(user, 10, scenario="pentru-tine", return_properties=True))
    return render_template_string('{% include "home.html" %}', labels=CATEGORIES,
                                  top=top["recomms"], personal=personal["recomms"])


@app.route("/stire/<item_id>")
def story(item_id):
    if "user" not in session:
        return redirect(url_for("login"))
    user = session["user"]
    item = api().send(GetItemValues(item_id))
    api().send(AddDetailView(user, item_id, cascade_create=True))  # click -> Recombee invata pe loc
    similar = api().send(RecommendItemsToItem(item_id, user, 5, scenario="stiri-similare", return_properties=True))
    return render_template_string('{% include "story.html" %}', labels=CATEGORIES,
                                  item=item, similar=similar["recomms"])


if __name__ == "__main__":
    app.run()