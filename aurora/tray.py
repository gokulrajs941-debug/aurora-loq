"""The icon next to the clock."""

from . import VERSION

BARS = [
    ((28, 62), (0, 162, 255)),
    ((52, 30), (0, 224, 168)),
    ((76, 44), (122, 92, 255)),
    ((100, 72), (255, 61, 154)),
]


def picture(size=64, on=True):
    """Draw the tray icon."""
    from PIL import Image, ImageDraw

    k = size * 4 / 128
    im = Image.new("RGBA", (size * 4, size * 4))
    d = ImageDraw.Draw(im)
    for (x, top), color in BARS:
        c = color if on else (120, 122, 126)
        d.rounded_rectangle([(x - 9.5) * k, (top - 14) * k, (x + 9.5) * k, 114 * k], 9.5 * k, fill=c)
    return im.resize((size, size), Image.LANCZOS)


def start(engine):
    """Show the icon. The app works without it, so a failure here is only reported."""
    try:
        import pystray
        from pystray import Menu
        from pystray import MenuItem as Item

        from .engine import AI_MODES

        names = {
            "autopilot": "Autopilot",
            "sound": "Music",
            "screen": "Screen",
            "habits": "Habits",
            "typing": "Typing",
            "game": "Game",
            "system": "System",
            "webcam": "Webcam",
            "sky": "Sky",
            "apps": "App colours",
        }

        def mode(m):
            return Item(
                names[m],
                lambda: engine.set({"mode": m, "on": True}),
                radio=True,
                checked=lambda item: engine.settings["mode"] == m,
            )

        def power():
            engine.set({"on": not engine.settings["on"]})
            icon.icon = picture(on=engine.settings["on"])

        def leave():
            engine.running = False

        icon = pystray.Icon(
            "AuroraLOQ",
            picture(on=engine.settings["on"]),
            f"Aurora LOQ {VERSION}",
            Menu(
                Item("Open controls", lambda: engine.open_window(), default=True),
                Item("Lights on", power, checked=lambda item: engine.settings["on"]),
                Item("Mode", Menu(*[mode(m) for m in AI_MODES])),
                Item(
                    "Focus timer",
                    lambda: engine.focus_timer(not engine.focus.phase),
                    checked=lambda item: bool(engine.focus.phase),
                ),
                Menu.SEPARATOR,
                Item("Quit", leave),
            ),
        )
        icon.run_detached()
        return icon
    except Exception as e:
        engine.tray_error = str(e)
        return None
