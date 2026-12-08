"""
Evaluation on dev impressions: Recombee vs. "most popular" (baseline).

For each impression:
- Recombee ranks the displayed news articles.
- The baseline ranks the news articles by their popularity in train.

Only users loaded into Recombee and articles
that exist in the Recombee catalog are evaluated.
Metrics: AUC and nDCG@10.

Example:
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
    """Calculates the probability that a clicked article ranks above an ignored one."""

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
    """Calculates nDCG for the top 10 news articles."""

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
    """Returns scores only for articles returned by Recombee."""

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

    return {
        recomm["id"]: -i
        for i, recomm in enumerate(response["recomms"])
    }


def mean(values):
    """Calculates the mean of valid values."""

    values = [v for v in values if v is not None]

    return sum(values) / len(values) if values else float("nan")


def main():
    """Loads the data, evaluates both recommendation methods, and prints the results."""
    parser = argparse.ArgumentParser()

    parser.add_argument("--train", required=True)
    parser.add_argument("--dev", required=True)

    parser.add_argument(
        "--max-users",
        type=int,
        default=2000,
        help="number of users loaded into Recombee"
    )

    parser.add_argument(
        "--n",
        type=int,
        default=200,
        help="number of dev impressions to evaluate"
    )

    args = parser.parse_args()

    # 1. Read the training data.
    train_all = read_behaviors(args.train)

    # 2. Select exactly the same users as in load.py.
    loaded_users = set(
        train_all["user_id"]
        .drop_duplicates()
        .head(args.max_users)
    )

    train = train_all[
        train_all["user_id"].isin(loaded_users)
    ]

    # 3. Calculate popularity using only the loaded users.
    popularity = Counter(
        news_id
        for imp in train["impressions"]
        for news_id, clicked in parse_impressions(imp)
        if clicked
    )

    # 4. Read dev and keep only the loaded users.
    dev = read_behaviors(args.dev)

    dev = dev[
        dev["user_id"].isin(loaded_users)
    ].head(args.n)

    print(f"Loaded users: {len(loaded_users)}")
    print(f"Eligible dev impressions: {len(dev)}")

    if dev.empty:
        print("No impressions found for the selected users.")
        return

    # 5. Connect to Recombee.
    client = recombee_client()

    results = {
        "Recombee": ([], []),
        "Most popular": ([], [])
    }

    total_candidates = 0
    available_candidates = 0
    impressions_with_candidates = 0

    # 6. Evaluate each impression.
    for index, row in enumerate(dev.itertuples(), start=1):

        parsed = parse_impressions(row.impressions)

        if not parsed:
            continue

        candidates, labels = zip(*parsed)

        total_candidates += len(candidates)

        # Recombee returns only articles that exist in its catalog.
        recombee = recombee_scores(
            client,
            row.user_id,
            candidates
        )

        # Keep the same candidates for both methods.
        available = [
            (candidate, label)
            for candidate, label in zip(candidates, labels)
            if candidate in recombee
        ]

        if not available:
            continue

        impressions_with_candidates += 1
        available_candidates += len(available)

        filtered_candidates, filtered_labels = zip(*available)

        recombee_filtered = [
            recombee[c]
            for c in filtered_candidates
        ]

        baseline = [
            popularity[c]
            for c in filtered_candidates
        ]

        for name, scores in [
            ("Recombee", recombee_filtered),
            ("Most popular", baseline)
        ]:
            results[name][0].append(
                auc(filtered_labels, scores)
            )

            results[name][1].append(
                ndcg_at_10(filtered_labels, scores)
            )

        if index % 100 == 0:
            print(f"Processed: {index}/{len(dev)}")

    # 7. Display the results.
    print("\n========== COVERAGE ==========")

    coverage = (
        available_candidates / total_candidates * 100
        if total_candidates else 0
    )

    print(
        f"Available candidates: "
        f"{available_candidates}/{total_candidates} ({coverage:.2f}%)"
    )

    print(
        f"Impressions with available candidates: "
        f"{impressions_with_candidates}/{len(dev)}"
    )

    print("\n========== RESULTS ==========")

    for name, (aucs, ndcgs) in results.items():
        print(
            f"{name:16} "
            f"AUC={mean(aucs):.3f}  "
            f"nDCG@10={mean(ndcgs):.3f}"
        )


if __name__ == "__main__":
    main()
