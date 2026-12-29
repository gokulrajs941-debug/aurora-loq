<img src="aurora/web/logo.svg" width="96" alt="Aurora LOQ logo">

# Aurora LOQ

AI lighting for Lenovo LOQ laptops with a 4-zone RGB keyboard. Everything runs on the laptop.

## Start

1. Install Python 3.11 to 3.14 from python.org if you don't have it.
2. Turn off keyboard lighting control in Lenovo Vantage or Legion Toolkit, or the two apps will fight.
3. Double-click `start.bat`. The first start downloads the Python packages.

The app runs hidden. Closing its window leaves the lights and shortcuts working: Ctrl+Alt+O or `start.bat` opens
the controls again, and Quit in the controls stops it.

To start it hidden every time you sign in to Windows, double-click `background-on.bat` once. `background-off.bat`
undoes that.

To only look for the keyboard and change nothing: `start.bat --check`
To try the app without touching the keyboard: `start.bat --simulate`

## AI modes

| Mode | What drives it |
| --- | --- |
| Music | YAMNet, a pretrained deep network (521 sound classes), picks the palette. An FFT moves the zones with bass, mids and treble. |
| Screen | K-means clustering finds the main colour in each quarter of the screen. |
| Habits | A small neural network trained on your laptop from the looks you mark with "I like this now". |
| Typing | Learns your normal speed online and shows how far above or below it you are, with a ripple from the side you press. |
| Autopilot | Fixed rules that choose one of the modes above from the current app and sound. |

If the lights look dim, raise Boost and Minimum glow. The keyboard already runs at its highest hardware level,
and white is the brightest colour it can make.

There are also ten classic effects, per-zone colours, profiles, white balance and a sleep timer.

## Shortcuts

Hold Ctrl + Alt and press a key. They work in any app while Aurora LOQ is running.

| Key | Action | Key | Action |
| --- | --- | --- | --- |
| L | Lights on or off | E | Next effect |
| 1 to 5 | Autopilot, Music, Screen, Habits, Typing | R | Surprise colours |
| + and - | Brighter, dimmer | T | I like this now |
| O | Open the window | | |

## Privacy

Sound, screen pictures and key presses are handled in memory and thrown away. Key presses become a zone
number at once. Habits are stored in `%LOCALAPPDATA%\AuroraLOQ` with the time, the type of app, processor load
and your colours. The control window works only on this laptop.

## Limits

- A keyboard with only white light can't show colours. The app then runs as a simulator.
- Per-key RGB keyboards use a different protocol and are not supported.
- Games in exclusive fullscreen may give the Screen mode a black picture. Borderless mode works.

## Notebook

`Aurora_LOQ.ipynb` holds all the code in one place, with explanations and small AI experiments. It rebuilds the
project in a separate folder, so it never changes the app.

## Tests

`python -m unittest discover -s tests`

## Credits

The keyboard protocol was documented by [L5P-Keyboard-RGB](https://github.com/4JX/L5P-Keyboard-RGB) and
[Lenovo Legion Toolkit](https://github.com/BartoszCichecki/LenovoLegionToolkit).
`models/yamnet.onnx` is Google's [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet)
(Apache 2.0, see `models/YAMNET-LICENSE.txt`), converted to ONNX from the MediaPipe TFLite file.
