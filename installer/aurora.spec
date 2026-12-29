# Builds the program folder:  pyinstaller installer/aurora.spec
import os
root = os.path.dirname(SPECPATH)
a = Analysis([os.path.join(root, "run.py")], pathex=[root],
             datas=[(os.path.join(root, "models"), "models"), (os.path.join(root, "aurora", "web"), "aurora/web")],
             hiddenimports=["cv2", "hid", "mss", "psutil", "pyaudiowpatch", "pynvml", "pystray._win32"],
             excludes=["tkinter", "matplotlib", "IPython", "PIL.ImageQt"])
a.binaries = [b for b in a.binaries if "videoio_ffmpeg" not in b[0]]      # 40 MB for video files, not webcams
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Aurora LOQ", console=False, upx=False,
          icon=os.path.join(SPECPATH, "aurora.ico"))
COLLECT(exe, a.binaries, a.datas, name="Aurora LOQ", upx=False)
