"""ChipForgeCLI.exe 进入点 (主控台程序).

    ChipForgeCLI.exe build <项目> | diag | export-docs | voice-server ...   → app.cli
    ChipForgeCLI.exe --run-module esptool <参数...>                          → 执行打包内的 Python 模组
"""
import multiprocessing
import runpy
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) >= 3 and sys.argv[1] == "--run-module":
        mod = sys.argv[2]
        sys.argv = [mod, *sys.argv[3:]]
        runpy.run_module(mod, run_name="__main__", alter_sys=True)
        sys.exit(0)
    from app.cli import main

    sys.exit(main())
