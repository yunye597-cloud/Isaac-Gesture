"""Also works with an existing embedded Python; no global installation changes."""
from pathlib import Path
import runpy
import site
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
site.addsitedir(str(ROOT/'.deps'))
# Prefer project dependencies over packages already in the chosen Python.
sys.path.insert(0, str(ROOT/'.deps'))
if '--tests' in sys.argv:
    import unittest
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover(str(ROOT/'tests')))
    sys.exit(not result.wasSuccessful())
if sys.stderr is None:
    (ROOT/'logs').mkdir(exist_ok=True)
    sys.stderr=sys.stdout=open(ROOT/'logs'/'startup.log','w',encoding='utf8',buffering=1)
    try:
        runpy.run_module('controller.app',run_name='__main__')
    except (Exception,SystemExit) as exc:
        if isinstance(exc,SystemExit) and not exc.code:
            raise
        import ctypes,traceback
        traceback.print_exc()
        ctypes.windll.user32.MessageBoxW(None,'控制器启动或运行失败，请查看 logs/startup.log。','Isaac Gesture',16)
        raise
else:
    runpy.run_module('controller.app',run_name='__main__')
