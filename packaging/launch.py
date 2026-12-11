"""Entry point of the Windows app. `Repress.exe --cli [options] files` runs without a window."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from repress.__main__ import main as cli
        sys.exit(cli(sys.argv[2:]))
    from repress.gui.app import main
    main()
