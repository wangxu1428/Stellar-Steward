"""Select distinct strong genomes from self-play history."""

from collections import defaultdict


def select(history, n=6):
    """Return up to n nonzero genomes, ranked by average and peak wins."""
    if not isinstance(history, list) or not history:
        raise ValueError("history must be a nonempty list")
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("n must be a nonnegative integer")

    by_genome = defaultdict(list)
    expected_width = None
    for generation in history:
        if not isinstance(generation, dict):
            raise ValueError("each generation must be a dict")
        population = generation.get("population")
        wins = generation.get("wins")
        if not isinstance(population, list) or not isinstance(wins, list):
            raise ValueError("population and wins must be lists")
        if len(population) != len(wins):
            raise ValueError("population and wins lengths differ")
        for genes, score in zip(population, wins):
            if not isinstance(genes, list):
                raise ValueError("each genome must be a list")
            if expected_width is None:
                expected_width = len(genes)
            if len(genes) != expected_width:
                raise ValueError("genome lengths differ")
            if any(
                isinstance(g, bool) or not isinstance(g, int) or g < 0 for g in genes
            ):
                raise ValueError("genes must be nonnegative integers")
            if isinstance(score, bool) or not isinstance(score, int) or score < 0:
                raise ValueError("wins must be nonnegative integers")
            by_genome[tuple(genes)].append(score)

    ranked = [(genome, scores) for genome, scores in by_genome.items() if any(genome)]
    ranked.sort(
        key=lambda item: (
            -sum(item[1]) / len(item[1]),
            -max(item[1]),
            item[0],
        )
    )
    return [list(genome) for genome, _ in ranked[:n]]
