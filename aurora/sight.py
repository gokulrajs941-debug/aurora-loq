"""Colours that stay easy to tell apart with colour blindness."""
import numpy as np

CHOICES = ["all", "redgreen", "blueyellow"]
# What someone sees, for red-green (deuteranopia) and blue-yellow (tritanopia). Machado and others, 2009.
SEES = {"redgreen": np.array([[.367322, .860646, -.227968], [.280085, .672501, .047413], [-.011820, .042940, .968881]]),
        "blueyellow": np.array([[1.255528, -.076749, -.178779], [-.078411, .930809, .147602], [.004733, .691367, .303900]])}
# Where the lost difference goes instead: into blue, or into red and brightness.
MOVE = {"redgreen": np.array([[0, 0, 0], [.4, 1, 0], [.9, 0, 1.]]), "blueyellow": np.array([[1, 0, .8], [0, 1, .5], [0, 0, 0.]])}
# Easy, busy, hard. Heat, battery, notification, danger, break.
SETS = {"all": {"load": [[0, .8, .5], [.6, .9, 0], [1, .45, 0], [1, .03, 0]], "heat": [1, .35, 0], "battery": [1, 0, 0], "note": [.6, .9, 1], "danger": [1, 0, 0]},
        "redgreen": {"load": [[0, .15, 1], [.35, .6, 1], [1, .9, .3], [1, .5, 0]], "heat": [1, .6, 0], "battery": [1, 1, 1], "note": [0, .35, 1], "danger": [1, .8, 0]},
        "blueyellow": {"load": [[0, .75, .75], [.8, .95, .95], [1, .45, .45], [1, 0, .05]], "heat": [1, .1, .1], "battery": [1, 1, 1], "note": [0, .8, .8], "danger": [1, 0, .1]}}


def seen(c, sight):
    return np.clip(np.asarray(c, float) @ SEES[sight].T, 0, 1) if sight != "all" else np.asarray(c, float)


def shift(c, sight):
    """Move the difference that would be lost into colours that can be seen."""
    if sight == "all":
        return c
    return np.clip(c + (c - seen(c, sight)) @ MOVE[sight].T, 0, 1)
