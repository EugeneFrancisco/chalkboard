import numpy as np


def fall_detected(state):
    excessive_lean = np.max(np.abs(state.tilt)) > .58
    knees_folded = np.min(state.q[3::6]) > 1.65
    return bool(excessive_lean or knees_folded)
