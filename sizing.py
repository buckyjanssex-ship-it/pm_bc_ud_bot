"""sizing.py — Kelly position sizing."""


def kelly_size(bankroll: float, prob: float, token_price: float,
               kelly_fraction: float = 0.25, max_pct: float = 0.15,
               min_stake: float = 0.50) -> float:
    """
    Fractional Kelly criterion.
    Returns stake in USDC, capped at max_pct of bankroll.
    """
    if token_price <= 0 or token_price >= 1:
        return 0.0
    b     = (1.0 / token_price) - 1.0    # net profit if win
    q     = 1.0 - prob
    kelly = (b * prob - q) / b
    frac  = max(0.0, kelly * kelly_fraction)
    stake = bankroll * frac
    stake = min(stake, bankroll * max_pct)
    stake = max(stake, min_stake) if stake >= min_stake else 0.0
    return round(stake, 2)
