"""Führt ein Skript im LibreOffice-Prozess aus (über die Test-Erweiterung)."""
import os
import sys

from lo_common import connect

ctx = connect()
drv = ctx.ServiceManager.createInstanceWithContext("de.riefenstahl.ki.TestDriver", ctx)
path = os.path.abspath(sys.argv[1])
if os.path.exists(path + ".out"):
    os.remove(path + ".out")
drv.trigger(path)
result = open(path + ".out", encoding="utf-8").read()
print(result)
sys.exit(1 if result.startswith("EXCEPTION") else 0)
