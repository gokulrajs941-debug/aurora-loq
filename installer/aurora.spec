# Builds the program folder:  pyinstaller installer/aurora.spec
import os
from PyInstaller.utils.hooks import collect_data_files
root = os.path.dirname(SPECPATH)
a = Analysis([os.path.join(root, "run.py")], pathex=[root],
             datas=[(os.path.join(root, "models"), "models"), (os.path.join(root, "aurora", "web"), "aurora/web"),
                    (os.path.join(root, "plugins", "*.py"), "plugins")] + collect_data_files("tzdata") + collect_data_files("icalendar") + collect_data_files("x_wr_timezone"),
             hiddenimports=["cv2", "hid", "mss", "psutil", "pyaudiowpatch", "pynvml", "pystray._win32", "segno", "icalendar", "recurring_ical_events", "tzdata"],
             excludes=["tkinter", "matplotlib", "IPython", "PIL.ImageQt"])
a.binaries = [b for b in a.binaries if "videoio_ffmpeg" not in b[0]]      # 40 MB for video files, not webcams
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Aurora LOQ", console=False, upx=False,
          icon=os.path.join(SPECPATH, "aurora.ico"))
COLLECT(exe, a.binaries, a.datas, name="Aurora LOQ", upx=False)
