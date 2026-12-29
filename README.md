<img src="aurora/web/logo.svg" width="96" alt="Aurora LOQ logo">

# Aurora LOQ

AI lighting for Lenovo LOQ laptops with a 4-zone RGB keyboard. Everything runs on the laptop.

## Install

1. Download [AuroraLOQ-Setup.exe](https://github.com/gokulrajs941-debug/aurora-loq/releases/latest/download/AuroraLOQ-Setup.exe)
   and open it. Python isn't needed. Windows may warn that the publisher is unknown, because the installer isn't
   signed with a paid certificate: choose "More info", then "Run anyway".
2. Turn off keyboard lighting control in Lenovo Vantage or Legion Toolkit, or the two apps will fight.

The app lives next to the clock. Click its icon to open the controls, or right-click for the lights, modes and Quit.
It replaces an older running copy by itself and keeps your settings. Once a day it looks on GitHub for a new version
and installs it when you aren't using the controls or a game. The switch at the bottom of the controls turns that off.

## Start from the source files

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
| Music | Finds the tempo and predicts each beat, so the flash lands on it. YAMNet, a pretrained deep network (521 sound classes), together with the key and tempo places the song between sad and happy, calm and wild, which sets the colours. |
| Screen | K-means clustering finds the main colour in each quarter of the screen. |
| Habits | A small neural network trained on your laptop from the looks you mark with "I like this now". |
| Typing | Learns your normal speed online and shows how far above or below it you are, with a ripple from the side you press. |
| Game | Your saved look for each game, or the screen's colours. Flashes on explosions (YAMNet) and pulses red when the screen's edges turn red. |
| System | Processor, graphics, memory and battery, one zone each, from green to red. |
| Webcam | Seven small MediaPipe networks read your expression (smile, surprise, frown, calm) and hand signs. Off until you turn it on. |
| Sky | The real height of the sun in your town, worked out on the laptop, with the current weather from [Open-Meteo](https://open-meteo.com/) on top. |
| App colours | A ready look for well-known programs. For others, clustering finds the main colours of the program's icon. |
| Autopilot | Fixed rules that choose one of the modes above from the current app and sound. |

If the lights look dim, raise Boost and Minimum glow. The keyboard already runs at its highest hardware level,
and white is the brightest colour it can make.

## Ask for lights

Type a look such as "rainy night in Tokyo" or an order such as "music mode". MiniLM, a small language model, compares
your words with about 50 scenes and mixes the colours of the closest ones.

To speak instead, press "Set up voice" once (108 MB download, 124 MB on disk), then hold Ctrl+Alt+V while you talk.
Moonshine, a small English speech model, runs on the processor. It can mishear short orders; the window shows what it
heard.

## Helper

Ordinary sentences: "make it calmer at night", "when I open Spotify, make it green", "start a 45 minute focus", "undo".
Rules find times, amounts and app names, and MiniLM finds the nearest thing the app can do. It is not a general chatbot,
which would need gigabytes.

## Pictures

"Take colours from a picture" (or drop one on the window) clusters the picture's colours into a look. The window sends
the app 48 x 48 colour values, never the picture itself, and nothing leaves the laptop.

## Play

Two games on the four zones, Reaction and Memory, and a full-screen music visualiser with three styles.

## Effect maker and sharing

Draw an animation with up to 32 steps on a grid: one row for each zone, one column for each moment. Any look can be
sent to a friend as a code or a small `.aurora` file. It holds colours and settings only.

## Webcam hand signs

Wave for the next effect, thumb up or down for brightness, V sign for surprise colours, fist for lights off, open hand
for lights on. Hold a sign still for a moment. They work in every mode while the webcam is on.

## AI stats

Shows how long each mode ran, at what hours, and how well the habit network knows your taste. For that it hides some of
your looks, learns from the rest, guesses the hidden ones, and compares itself with always guessing your average look.

## My day

- **Schedule:** a profile, a mode or lights off at set times on set days.
- **Smart sleep:** learns how long your usual pauses are and dims after a longer one. It stays on while you watch or play,
  goes dark when Windows is locked, and uses the webcam to notice you leaving if the webcam is on.
- **Colour vision** (in Settings): alerts, meters and AI colours that are easier to tell apart with red-green or
  blue-yellow colour blindness.

## Typing coach

Off until you turn it on. It counts key presses, and corrections with Backspace or Delete, to show words a minute and
how much you keep, day by day. When you get slower and correct more than earlier in the same sitting, the keys breathe
orange. That is a hint, not a medical measurement.

## Focus timer and alerts

The focus timer shows calm light that runs down zone by zone, then warm light for the break, until you stop it.
Alerts flash the keys for heat, low battery and new notifications. Each has its own switch.

There are also ten classic effects, per-zone colours, profiles, white balance and a sleep timer.

## Shortcuts

Hold Ctrl + Alt and press a key. They work in any app while Aurora LOQ is running.

| Key | Action | Key | Action |
| --- | --- | --- | --- |
| L | Lights on or off | E | Next effect |
| 1 to 5 | Autopilot, Music, Screen, Habits, Typing | R | Surprise colours |
| + and - | Brighter, dimmer | T | I like this now |
| 6 to 0 | Game, System, Webcam, Sky, App colours | F | Focus timer on or off |
| V | Hold and speak | O | Open the window |

## Countdown, downloads and calendar

A countdown fills the keys from left to right and then celebrates. "Set a timer for 10 minutes" works too. When a
browser download over 20 MB ends, the keys fill in green once. Browsers don't say how big a download will be, so there
is no progress bar for them. For meetings and classes, paste your calendar's private iCal address on the My day page.

## Phone remote

Off until you turn it on in Settings. Scan the code with your phone while both are on the same Wi-Fi. The page is a
separate small server that can only change lights. It asks for the random code in the address, but the connection is
plain HTTP, so use it at home and not on public Wi-Fi. "Make a new code" locks out old phones.

## Plugins

An effect can be a small Python file. `plugins/comet.py` is an example with comments. Put files in
`%LOCALAPPDATA%\AuroraLOQ\plugins` or add them on the Effect maker page. A plugin can do anything a program can, so none
runs until you read it and turn it on, and it is off again if the file changes. To share one, send the file, or open a
pull request that adds it to `plugins/`.

## Privacy

The calendar address is kept in `calendar.json` on the laptop and used only to read the calendar. Calendar events stay
in memory. For downloads the app looks at the sizes of unfinished files in the Downloads folder.

Sound, screen pictures and key presses are handled in memory and thrown away. Key presses become a zone
number at once. Habits are stored in `%LOCALAPPDATA%\AuroraLOQ` with the time, the type of app, processor load
and your colours. The control window works only on this laptop.

Sky mode sends the town you type to Open-Meteo, then its position rounded to about 10 km. Without a town it sends
nothing. The typing coach
saves daily totals in `typing.json`, never which keys. The length of your pauses is kept in `pauses.json` as plain seconds. The app looks on GitHub for updates.

The webcam opens only when you turn it on in the controls, and it is always off after a restart. A picture is looked at
once in memory and thrown away. The stats are counts in `%LOCALAPPDATA%\AuroraLOQ\stats.json` and never leave the laptop.

The microphone is open only while you hold the talk key or button, for 8 seconds at most, and the recording is never
saved. For notification alerts the app reads the number of the newest notification, never its text or sender. A game's
program name is saved only when you save a look for it.

## Limits

- A keyboard with only white light can't show colours. The app then runs as a simulator.
- Per-key RGB keyboards use a different protocol and are not supported.
- Games in exclusive fullscreen may give the Screen mode a black picture. Borderless mode works.

- Low health is a guess from red screen edges, so it works only in games that show damage that way.
- Some laptops don't give Windows a working processor temperature. System then uses load alone, and the heat alert
  watches only the graphics chip.
- On battery the app doesn't ask the NVIDIA chip for its temperature, because that would keep it awake.

## Build the installer

GitHub builds, installs and tests it on every push. Publishing a release whose tag matches `aurora/__init__.py`, such as
`v2.0.0`, adds the installer to it a few minutes later. To build it on Windows: `pip install -r requirements.txt pyinstaller`, then
`pyinstaller installer/aurora.spec`, then `iscc installer\aurora.iss` with Inno Setup 6.

- The tempo can come out at half or double speed, and songs without a steady pulse fall back to simple bass flashes.
- The song's mood is an estimate from a few measurements, not a judgement of the song.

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
`models/minilm.onnx` is [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
(Apache 2.0, same licence text), compressed to 8-bit numbers. Voice uses
[Moonshine tiny](https://github.com/usefulsensors/moonshine) (MIT), downloaded in the
[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) format.
The hand and face networks are from [MediaPipe](https://github.com/google-ai-edge/mediapipe) (Apache 2.0, same licence
text), converted to ONNX.
