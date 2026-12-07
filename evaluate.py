
"""
Evaluare pe afisarile din dev: Recombee vs. 'cele mai citite' (baseline).

Pentru fiecare afisare:
- Recombee ordoneaza stirile afisate.
- Baseline ordoneaza stirile dupa popularitatea din train.

Se evalueaza doar utilizatorii incarcati in Recombee.
Metrici: AUC si nDCG@10.

Exemplu:
python evaluate.py --train MINDsmall_train/behaviors.tsv \
                   --dev MINDsmall_dev/behaviors.tsv \
                   --max-users 2000 --n 1000
"""

import argparse
import math
from collections import Counter

from recombee_api_client.api_requests import RecommendItemsToUser

from common import parse_impressions, read_behaviors, recombee_client


def auc(labels, scores):
    """Probabilitatea ca o stire cu click sa fie peste una ignorata."""

    pos = [s for label, s in zip(labels, scores) if label]
    neg = [s for label, s in zip(labels, scores) if not label]

    if not pos or not neg:
        return None

    wins = sum(
        (p > n) + 0.5 * (p == n)
        for p in pos
        for n in neg
    )

    return wins / (len(pos) * len(neg))


def ndcg_at_10(labels, scores):
    """Calculeaza nDCG pentru primele 10 stiri."""

    ranked = [
        label
        for _, label in sorted(
            zip(scores, labels),
            key=lambda pair: -pair[0]
        )
    ][:10]

    dcg = sum(
        label / math.log2(i + 2)
        for i, label in enumerate(ranked)
    )

    ideal = sum(
        1 / math.log2(i + 2)
        for i in range(min(10, sum(labels)))
    )

    return dcg / ideal if ideal else None


def recombee_scores(client, user, candidates):
    """Ii cerem lui Recombee sa ordoneze exact stirile din afisare."""

    ids = ", ".join(f'"{c}"' for c in candidates)

    response = client.send(
        RecommendItemsToUser(
            user,
            len(candidates),
            scenario="evaluare",
            cascade_create=False,
            filter=f"'itemId' in {{{ids}}}"
        )
    )

    rank = {
        recomm["id"]: i
        for i, recomm in enumerate(response["recomms"])
    }

    # Scor mai mare = pozitie mai buna.
    # Stirile nereturnate primesc ultimul loc.
    return [
        -rank.get(c, len(candidates))
        for c in candidates
    ]


def mean(values):
    """Media valorilor valide."""

    values = [v for v in values if v is not None]

    return sum(values) / len(values) if values else float("nan")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--train", required=True)
    parser.add_argument("--dev", required=True)

    parser.add_argument(
        "--max-users",
        type=int,
        default=2000,
        help="numarul de utilizatori incarcati in Recombee"
    )

    parser.add_argument(
        "--n",
        type=int,
        default=200,
        help="cate afisari din dev evaluam"
    )

    args = parser.parse_args()

    # 1. Citim datele de train.
    train_all = read_behaviors(args.train)

    # 2. Selectam exact aceiasi utilizatori ca in load.py.
    loaded_users = set(
        train_all["user_id"]
        .drop_duplicates()
        .head(args.max_users)
    )

    train = train_all[
        train_all["user_id"].isin(loaded_users)
    ]

    # 3. Popularitatea se calculeaza doar pe utilizatorii incarcati.
    popularity = Counter(
        news_id
        for imp in train["impressions"]
        for news_id, clicked in parse_impressions(imp)
        if clicked
    )

    # 4. Citim dev si pastram doar utilizatorii incarcati.
    dev = read_behaviors(args.dev)

    dev = dev[
        dev["user_id"].isin(loaded_users)
    ].head(args.n)

    print(f"Utilizatori incarcati: {len(loaded_users)}")
    print(f"Afisari eligibile in dev: {len(dev)}")

    if dev.empty:
        print("Nu exista afisari pentru utilizatorii selectati.")
        return

    # 5. Conectare la Recombee.
    client = recombee_client()

    results = {
        "Recombee": ([], []),
        "Cele mai citite": ([], [])
    }

    # 6. Evaluam fiecare afisare.
    for index, row in enumerate(dev.itertuples(), start=1):

        parsed = parse_impressions(row.impressions)

        if not parsed:
            continue

        candidates, labels = zip(*parsed)

        recombee = recombee_scores(
            client,
            row.user_id,
            candidates
        )

        baseline = [
            popularity[c]
            for c in candidates
        ]

        for name, scores in [
            ("Recombee", recombee),
            ("Cele mai citite", baseline)
        ]:
            results[name][0].append(
                auc(labels, scores)
            )

            results[name][1].append(
                ndcg_at_10(labels, scores)
            )

        if index % 100 == 0:
            print(f"Procesate: {index}/{len(dev)}")

    # 7. Afisam rezultatele.
    print("\n========== REZULTATE ==========")

    for name, (aucs, ndcgs) in results.items():
        print(
            f"{name:16} "
            f"AUC={mean(aucs):.3f}  "
            f"nDCG@10={mean(ndcgs):.3f}"
        )


if __name__ == "__main__":
    main()
