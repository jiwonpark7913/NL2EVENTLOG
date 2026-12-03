"""Compute method-independent occurrence and Activity partition metrics."""

from collections import Counter, defaultdict, deque
from math import comb


def event_metrics(tp, predicted, gold):
    """PURPOSE: Report micro-compatible occurrence metrics and their denominators.
    INPUT: Cardinalities including duplicates. OUTPUT: TP, FP, FN, precision, recall and F1.
    """
    return {"tp": tp, "fp": predicted - tp, "fn": gold - tp,
            "predicted": predicted, "gold": gold, "precision": tp / predicted if predicted else float(gold == 0),
            "recall": tp / gold if gold else float(predicted == 0),
            "f1": 2 * tp / (predicted + gold) if predicted + gold else 1.0}


def maximum_occurrences(left, right, allowed):
    """PURPOSE: Maximize one-to-one matches over eligible label edges with duplicate capacity.
    INPUT: Gold and predicted type counts plus their allowed index pairs. OUTPUT: Maximum integer flow.
    """
    source, sink = -1, -2
    graph = defaultdict(dict)
    for i, n in enumerate(left):
        graph[source][i] = n
        graph[i][source] = 0
    for j, n in enumerate(right, len(left)):
        graph[j][sink] = n
        graph[sink][j] = 0
    for i, j in allowed:
        target = len(left) + j
        graph[i][target] = min(left[i], right[j])
        graph[target][i] = 0
    flow = 0
    while True:
        parent = {source: None}
        queue = deque([source])
        while queue and sink not in parent:
            start = queue.popleft()
            for end, residual in graph[start].items():
                if residual and end not in parent:
                    parent[end] = start
                    queue.append(end)
        if sink not in parent:
            return flow
        path = []
        node = sink
        while node != source:
            path.append((parent[node], node))
            node = parent[node]
        capacity = min(graph[u][v] for u, v in path)
        for u, v in path:
            graph[u][v] -= capacity
            graph[v][u] += capacity
        flow += capacity


def adjudicated(condition, decisions):
    """PURPOSE: Score an output using a frozen registry and two admissible matching graphs.
    INPUT: Condition with indexed source buckets and review-ID decisions.
    OUTPUT: Three-way Joint Exact and lower/upper micro-compatible TP counts.
    """
    lower = upper = 0
    joint_remaining = Counter(condition.get("eligible_gold_by_group", {}))
    for bucket in condition.get("source_buckets", ()):
        outcomes = [(i, j, decisions.get(review_id)) for i, j, review_id in bucket["edges"]]
        confirmed = [(i, j) for i, j, decision in outcomes if decision == "equivalent"]
        possible = [(i, j) for i, j, decision in outcomes if decision != "non_equivalent"]
        left, right = bucket["gold"], bucket["predicted"]
        lower += maximum_occurrences(left, right, confirmed) * bucket["coordinates"]
        matched = maximum_occurrences(left, right, possible) * bucket["coordinates"]
        upper += matched
        if (group := bucket.get("unverified_group")) is not None:
            joint_remaining[group] -= matched
    predicted, gold = condition["predicted_events"], condition["gold_events"]
    if "physical_status" in condition:
        possible_unverified = joint_remaining & Counter(condition.get("unverified_predicted_by_group", {}))
        upper += possible_unverified.total()
        physical = condition["physical_status"]
        if physical == "confirmed_non_exact" or upper != gold:
            status = "confirmed_non_exact"
        elif physical == "confirmed_exact" and lower == gold:
            status = "confirmed_exact"
        else:
            status = "unresolved"
        return {"joint": status, "lower": event_metrics(lower, predicted, gold),
                "upper": event_metrics(upper, predicted, gold)}
    extraction = (condition.get("extraction") or {}).get("exact_match")
    if extraction is None or condition.get("replay") == "differs":
        status = "unresolved"
    elif not extraction or upper != gold:
        status = "confirmed_non_exact"
    elif lower == gold:
        status = "confirmed_exact"
    else:
        status = "unresolved"
    if extraction is None or condition.get("replay") == "differs":
        # No reliable extraction grade for the output. Preserve archived event counts and use their physical ceiling.
        lower, upper = 0, min(predicted, gold)
    return {"joint": status, "lower": event_metrics(lower, predicted, gold),
            "upper": event_metrics(upper, predicted, gold)}


def partition(extraction_exact, source_shapes):
    """PURPOSE: Evaluate grouping using an invariant contingency table.
    INPUT: Proven full Extraction Exact and counted raw-activity bucket shapes.
    OUTPUT: Partition Exacts, pair counts and merge/split counts, or an explicit exclusion.
    """
    if not extraction_exact:
        return {"status": "ineligible_extraction"}
    cells = Counter()
    for gold, predicted, coordinates in source_shapes:
        left, right = Counter(), Counter()
        for key, count in gold:
            left[key[0]] += count
        for key, count in predicted:
            right[key[0]] += count
        if left.total() != right.total():
            raise ValueError("Exact extraction must preserve every coordinate capacity")
        if left.total() > 1:
            return {"status": "ambiguous_correspondence"}
        for g, gold_count in left.items():
            for p, predicted_count in right.items():
                cells[g, p] += min(gold_count, predicted_count) * coordinates

    gold_sizes, predicted_sizes = Counter(), Counter()
    gold_groups, predicted_groups = defaultdict(set), defaultdict(set)
    for (g, p), count in cells.items():
        gold_sizes[g] += count
        predicted_sizes[p] += count
        gold_groups[g].add(p)
        predicted_groups[p].add(g)
    tp = sum(comb(n, 2) for n in cells.values())
    gold_pairs = sum(comb(n, 2) for n in gold_sizes.values())
    predicted_pairs = sum(comb(n, 2) for n in predicted_sizes.values())
    splits = sum(len(v) > 1 for v in gold_groups.values())
    merges = sum(len(v) > 1 for v in predicted_groups.values())
    relation = ('mixed' if merges and splits else 'refinement' if splits
                else 'coarsening' if merges else 'equal_up_to_renaming')
    return {"status": "evaluated", "exact": splits == merges == 0, "relationship": relation,
            "pairs": event_metrics(tp, predicted_pairs, gold_pairs), "merges": merges, "splits": splits}


