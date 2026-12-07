"""Evaluare pe afisarile din dev: Recombee vs. 'cele mai citite' (baseline).

Pentru fiecare afisare: stirile aratate, ordonate de fiecare metoda.
Bun = stirile pe care s-a dat click ajung sus. Metrici: AUC si nDCG@10.

Exemplu:
  python evaluate.py --train MINDsmall_train/behaviors.tsv --dev MINDsmall_dev/behaviors.tsv --n 200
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
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def ndcg_at_10(labels, scores):
    ranked = [label for _, label in sorted(zip(scores, labels), key=lambda pair: -pair[0])][:10]
    dcg = sum(label / math.log2(i + 2) for i, label in enumerate(ranked))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(10, sum(labels))))
    return dcg / ideal if ideal else None


def recombee_scores(client, user, candidates):
    """Ii cerem lui Recombee sa ordoneze exact stirile din afisare."""
    ids = ", ".join(f'"{c}"' for c in candidates)
    response = client.send(RecommendItemsToUser(
        user, len(candidates), scenario="evaluare", cascade_create=True, filter=f"'itemId' in {{{ids}}}"))
    rank = {recomm["id"]: i for i, recomm in enumerate(response["recomms"])}
    return [-rank.get(c, len(candidates)) for c in candidates]


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", required=True)
    parser.add_argument("--dev", required=True)
    parser.add_argument("--n", type=int, default=200, help="cate afisari din dev evaluam")
    args = parser.parse_args()

    train = read_behaviors(args.train)
    popularity = Counter(news_id for imp in train["impressions"]
                         for news_id, clicked in parse_impressions(imp) if clicked)
    client = recombee_client()

    results = {"Recombee": ([], []), "Cele mai citite": ([], [])}
    for row in read_behaviors(args.dev).head(args.n).itertuples():
        candidates, labels = zip(*parse_impressions(row.impressions))
        for name, scores in [("Recombee", recombee_scores(client, row.user_id, candidates)),
                             ("Cele mai citite", [popularity[c] for c in candidates])]:
            results[name][0].append(auc(labels, scores))
            results[name][1].append(ndcg_at_10(labels, scores))

    for name, (aucs, ndcgs) in results.items():
        print(f"{name:16} AUC={mean(aucs):.3f}  nDCG@10={mean(ndcgs):.3f}")


if __name__ == "__main__":
    main()
