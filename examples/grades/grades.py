"""Turn exam scores (0 to 100) into results."""


def average(scores):
    """Mean of the scores; an empty list is an error."""
    if not scores:
        raise ValueError("no scores")
    return sum(scores) / len(scores)


def letter(score):
    """A from 80, B from 65, C from 50, D from 40, otherwise F."""
    if score >= 80:
        return "A"
    if score >= 65:
        return "B"
    if score >= 50:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def late_penalty(score, days):
    """Take off 5 points per day late, at most 20, never below zero."""
    if days <= 0:
        return score
    return max(0, score - min(20, 5 * days))


def passed(scores, minimum=40):
    """Every paper must reach the minimum and the average must reach 50."""
    return all(score >= minimum for score in scores) and average(scores) >= 50


def rank(results, name):
    """1 for the best score; equal scores share the better place."""
    own = results[name]
    return 1 + sum(score > own for score in results.values())
