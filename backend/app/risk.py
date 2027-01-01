from math import isfinite


def calculate_position(
    *,
    capital: float,
    risk_percent: float,
    entry: float,
    stop: float,
    target: float,
    side: str,
    contract_multiplier: float = 1.0,
    quote_to_account: float = 1.0,
    fee_percent: float = 0.0,
    leverage: float | None = None,
) -> dict:
    values = (capital, risk_percent, entry, stop, target, contract_multiplier, quote_to_account, fee_percent)
    if not all(isfinite(value) for value in values):
        raise ValueError("all numeric inputs must be finite")
    if capital <= 0 or entry <= 0 or contract_multiplier <= 0 or quote_to_account <= 0:
        raise ValueError("capital, entry, multiplier and conversion must be positive")
    if not 0 < risk_percent <= 100 or fee_percent < 0:
        raise ValueError("risk must be in (0, 100] and fees cannot be negative")
    if side not in ("LONG", "SHORT"):
        raise ValueError("side must be LONG or SHORT")
    if side == "LONG" and not (0 < stop < entry < target):
        raise ValueError("LONG requires 0 < stop < entry < target")
    if side == "SHORT" and not (0 < target < entry < stop):
        raise ValueError("SHORT requires 0 < target < entry < stop")
    if leverage is not None and (not isfinite(leverage) or leverage < 1):
        raise ValueError("leverage must be at least 1")

    conversion = contract_multiplier * quote_to_account
    stop_distance = abs(entry - stop)
    target_distance = abs(target - entry)
    risk_budget = capital * risk_percent / 100
    fee_rate = fee_percent / 100
    risk_per_unit_with_fees = (stop_distance + (entry + stop) * fee_rate) * conversion
    quantity = risk_budget / risk_per_unit_with_fees
    warnings = []
    if leverage is not None:
        max_quantity = capital * leverage / (entry * conversion)
        if quantity > max_quantity:
            quantity = max_quantity
            warnings.append("La taille a été plafonnée par le capital et l'effet de levier.")
    exposure = quantity * entry * conversion
    fees = quantity * (entry + target) * conversion * fee_rate
    theoretical_loss = quantity * (stop_distance + (entry + stop) * fee_rate) * conversion
    theoretical_profit = quantity * target_distance * conversion - fees
    if exposure > capital:
        warnings.append("L'exposition notionnelle dépasse le capital disponible.")
    return {
        "quantity": quantity,
        "exposure": exposure,
        "risk_budget": risk_budget,
        "theoretical_loss": theoretical_loss,
        "theoretical_profit": theoretical_profit,
        "stop_distance": stop_distance,
        "target_distance": target_distance,
        "risk_reward": target_distance / stop_distance,
        "fees_estimate": fees,
        "warnings": warnings,
    }
