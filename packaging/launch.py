"""Entry point of the Windows app.

    Repress.exe                         the window
    Repress.exe files...                the window, with these files queued (right-click menu)
    Repress.exe --cli [options] files   no window; --log PATH writes the output to a file
                                        (the exe has no console of its own)
"""
import multiprocessing
import sys


def cli() -> int:
    args = sys.argv[2:]
    log = None
    if "--log" in args:
        i = args.index("--log")
        log = open(args[i + 1], "w", encoding="utf-8", buffering=1)
        del args[i:i + 2]
    if log or sys.stdout is None:
        import os
        sys.stdout = sys.stderr = log or open(os.devnull, "w")
    try:
        from repress.__main__ import main
        return main(args) or 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 1
    except BaseException:  # noqa: BLE001  (show why, then fail)
        import traceback
        traceback.print_exc()
        return 2
    finally:
        if log:
            log.close()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        sys.exit(cli())
    from repress.gui.app import main
    main()
