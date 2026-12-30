"""Scalar diagnostics without retaining references to simulator state."""


def frame(state, watts, fell, timeout, terms):
    return {
        "speed_mps": float(state.speed),
        "distance_m": float(state.x),
        "power_w": watts,
        "fell": fell,
        "timeout": timeout,
        "double_support": bool(state.contact.all()),
        "reward_terms": terms,
    }
