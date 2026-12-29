"""Colours that stay easy to tell apart with colour blindness."""

import numpy as np

CHOICES = ["all", "redgreen", "blueyellow"]
# What someone sees, for red-green (deuteranopia) and blue-yellow (tritanopia). Machado and others, 2009.
SEES = {
    "redgreen": np.array(
        [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]
    ),
    "blueyellow": np.array(
        [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]
    ),
}
# Where the lost difference goes instead: into blue, or into red and brightness.
MOVE = {
    "redgreen": np.array([[0, 0, 0], [0.4, 1, 0], [0.9, 0, 1.0]]),
    "blueyellow": np.array([[1, 0, 0.8], [0, 1, 0.5], [0, 0, 0.0]]),
}
# Easy, busy, hard. Heat, battery, notification, danger, break.
SETS = {
    "all": {
        "load": [[0, 0.8, 0.5], [0.6, 0.9, 0], [1, 0.45, 0], [1, 0.03, 0]],
        "heat": [1, 0.35, 0],
        "battery": [1, 0, 0],
        "note": [0.6, 0.9, 1],
        "danger": [1, 0, 0],
    },
    "redgreen": {
        "load": [[0, 0.15, 1], [0.35, 0.6, 1], [1, 0.9, 0.3], [1, 0.5, 0]],
        "heat": [1, 0.6, 0],
        "battery": [1, 1, 1],
        "note": [0, 0.35, 1],
        "danger": [1, 0.8, 0],
    },
    "blueyellow": {
        "load": [[0, 0.75, 0.75], [0.8, 0.95, 0.95], [1, 0.45, 0.45], [1, 0, 0.05]],
        "heat": [1, 0.1, 0.1],
        "battery": [1, 1, 1],
        "note": [0, 0.8, 0.8],
        "danger": [1, 0, 0.1],
    },
}


def seen(c, sight):
    """The colours as someone with this colour vision sees them."""
    return np.clip(np.asarray(c, float) @ SEES[sight].T, 0, 1) if sight != "all" else np.asarray(c, float)


def shift(c, sight):
    """Move the difference that would be lost into colours that can be seen."""
    if sight == "all":
        return c
    return np.clip(c + (c - seen(c, sight)) @ MOVE[sight].T, 0, 1)
