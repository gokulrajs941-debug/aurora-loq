<img src="aurora/web/logo.svg" width="96" alt="Aurora LOQ logo">

# Aurora LOQ: AI keyboard lighting for Windows

[![tests](https://github.com/gokulrajs941-debug/aurora-loq/actions/workflows/test.yml/badge.svg)](https://github.com/gokulrajs941-debug/aurora-loq/actions/workflows/test.yml)
[![windows app](https://github.com/gokulrajs941-debug/aurora-loq/actions/workflows/release.yml/badge.svg)](https://github.com/gokulrajs941-debug/aurora-loq/actions/workflows/release.yml)

My Lenovo LOQ laptop has a four-zone RGB keyboard, and I wanted it to do more than cycle through colours. Aurora LOQ is a
Windows app that lets the lights react to music, games, typing, the weather, hand signs and plain English. The machine
learning models run on the laptop itself, with no cloud account.

![The app's live keyboard view, running through four effects](docs/keyboard.gif)

**[Download for Windows](https://github.com/gokulrajs941-debug/aurora-loq/releases/latest/download/AuroraLOQ-Setup.exe)** ·
[User guide](docs/GUIDE.md) · [All the code in one notebook](Aurora_LOQ.ipynb)

## What it does

- **Follows music.** It works out the tempo and predicts the next beat, so the flash lands on time instead of late.
- **Understands requests.** Type "rainy night in Tokyo" or "make it calmer at night" and it finds a matching look or adds
  it to your daily schedule.
- **Learns your taste.** Press "I like this now" and a small neural network learns which colours you like at which time.
- **Sees hand signs.** With the webcam on, a thumbs up makes the keys brighter and a fist turns them off. The webcam stays
  off until you switch it on.
- **Helps during the day.** Focus timer, calendar reminders, low-battery and heat alerts, and a typing coach.
- **Opens up to others.** You can draw effects, share them as a code, control the lights from a phone, or write a plugin
  in Python.

| Choosing a mode | Asking in plain English |
| --- | --- |
| ![The Lights page with its AI modes](docs/lights.jpg) | ![The Helper page answering three requests](docs/helper.jpg) |
| **Drawing an effect** | **Phone remote** |
| ![The effect maker with a colour grid](docs/maker.jpg) | <img src="docs/phone.jpg" width="260" alt="The phone page with colours and modes"> |

The pictures come from the app's simulator, which shows the same colours the keyboard is sent.

## Skills and tools used

| Area | In this project |
| --- | --- |
| Programming | Python, JavaScript, HTML, CSS, PowerShell, object-oriented design, multithreading |
| Machine learning | Neural network written in NumPy with backpropagation and the Adam optimiser, K-means clustering, model evaluation on held-out data |
| Deep learning | ONNX Runtime, pretrained models (YAMNet, MiniLM, MediaPipe), TensorFlow Lite to ONNX conversion, on-device inference |
| Natural language processing (NLP) | Sentence embeddings, semantic similarity, intent recognition, speech recognition (speech to text) |
| Computer vision | OpenCV, hand gesture recognition, facial expression recognition, image processing |
| Audio signal processing | Fast Fourier transform (FFT), autocorrelation, real-time beat tracking |
| Hardware and Windows | USB HID protocol, Windows API through ctypes, system tray, global shortcuts, sensor monitoring |
| Web and APIs | HTTP server, JSON API, server-sent events, HTML canvas, responsive design, weather and iCalendar integration |
| Testing and delivery | Unit testing, continuous integration (CI/CD) with GitHub Actions, PyInstaller, Inno Setup, automatic updates, Git |
| Security and privacy | Access tokens, Content Security Policy, checksum verification, local data storage |

## How it works

```mermaid
flowchart LR
    A["Inputs: sound, screen, typing, webcam, apps, sensors"] --> B["AI models and signal processing"]
    C["Requests: text, voice, phone, schedule"] --> D["Engine, 30 frames a second"]
    B --> D
    D --> E["USB driver"] --> F["Keyboard"]
    D --> G["Control window and phone page"]
```

Each input has its own background thread, so a slow model never holds up the lights. The engine asks the current mode for
four colours, smooths them, adds alerts, and sends a 33-byte message to the keyboard. If no supported keyboard is found,
the app runs as a simulator, which is also how most of the tests run.

Good places to start reading:

| File | What is in it |
| --- | --- |
| [`aurora/beat.py`](aurora/beat.py) | Beat tracking with FFT and autocorrelation |
| [`aurora/habits.py`](aurora/habits.py) | The neural network, written without a machine learning library |
| [`aurora/chat.py`](aurora/chat.py) | Turning a sentence into an action |
| [`aurora/vision.py`](aurora/vision.py) | Hand and face networks |
| [`aurora/engine.py`](aurora/engine.py) | The main loop that brings it all together |

## Test results

| What was measured | Result |
| --- | --- |
| Automated tests | 59 tests, all passing |
| Installer | Installed, started, updated and removed on a clean Windows machine by GitHub Actions on every push |
| Beat timing | Typical error of 1 to 10 ms on five made-up drum tracks from 72 to 174 BPM |
| Sound recognition (YAMNet) | About 1 ms for one second of sound |
| Sentence understanding (MiniLM) | About 1 ms for a sentence |
| Finding a hand or face | About 12 ms and 3 ms for a 640 x 480 picture |
| Hand signs | Same answer as Google's MediaPipe on 5 of 6 sample photos of hands |

Speed was measured on a 4-core cloud machine without a graphics chip, with pictures and sound made of random noise. You
can repeat the timing tests with `python tools/measure.py`. Two honest limits: the 174 BPM track was read as half its speed
(87 BPM), and real songs are harder to follow than a clean drum track.

**Tried on my laptop, a Lenovo LOQ 15IRX9:** keyboard control, shortcuts, voice, describing a look,
alerts and the focus timer. Game mode still needs a try in a real game. The newer features in version 2.4, such as the webcam, phone remote and calendar, pass their
automated tests, but I am still trying them on the laptop.

## How I used AI to build it

I built this project with Claude, an AI assistant from Anthropic. I set the goal, chose the features and the design, tried
the app on my own laptop, reported what didn't work and published the releases. Claude wrote most of the code and the
tests, and the commit history shows this openly.

## Run it yourself

To use the app, download the installer above. The [user guide](docs/GUIDE.md) covers setup, shortcuts, privacy and limits.

To run it from the source code with Python 3.11 to 3.14:

```
pip install -r requirements.txt
python run.py --simulate
python -m unittest discover -s tests
```

`--simulate` shows the lights on screen and leaves your keyboard alone.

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
