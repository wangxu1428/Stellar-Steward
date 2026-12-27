"""Three test cases from docs/experiments.md. Two identical ships, one per identical yard."""
def optimal_pair(travel_days, busy_until=0, trade=288, minerals=60):
    start = 180 - travel_days - 60
    if start < busy_until:
        return None
    for groups in range(7):
        for order in range(11):
            # Sell nothing. Cash measured in fifths for a price of 4 x 1.2.
            if order * 24 * 6 > trade * 5 or groups * 6 * 5 > minerals:
                continue
            ticks = start // 30
            if 130 + ticks * order + max(ticks - 1, 0) * groups * 3 >= 172:
                return start, groups, order
    return None


if __name__ == "__main__":
    assert __debug__
    assert optimal_pair(0) == (120, 1, 9)
    assert optimal_pair(30) == (90, 2, 10)
    assert optimal_pair(30, 90) == (90, 2, 10)
    assert optimal_pair(30, 91) is None
    assert optimal_pair(30, trade=287) is None
    assert optimal_pair(30, minerals=59) is None
    print("Six deadline and budget checks passed.")
