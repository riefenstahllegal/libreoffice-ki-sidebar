"""Nur für Tests: führt ein Python-Skript im LibreOffice-Prozess aus.
Wird NICHT mit der Erweiterung ausgeliefert."""
import traceback
import unohelper
from com.sun.star.task import XJobExecutor


class Driver(unohelper.Base, XJobExecutor):
    def __init__(self, ctx):
        self.ctx = ctx

    def trigger(self, path):
        out = path + ".out"
        try:
            ns = {"CTX": self.ctx, "__name__": "__harness__"}
            with open(path, encoding="utf-8") as fh:
                exec(compile(fh.read(), path, "exec"), ns)
            result = ns.get("RESULT", "ok")
        except Exception:
            result = "EXCEPTION\n" + traceback.format_exc()
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(str(result))


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(Driver, "de.riefenstahl.ki.TestDriver", ("de.riefenstahl.ki.TestDriver",))
