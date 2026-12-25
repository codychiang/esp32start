"""ChipForge.exe 进入点 (视窗程序, 没有主控台)."""
import multiprocessing
import sys

from app.main import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
