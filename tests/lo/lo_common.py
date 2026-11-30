import uno, time
from com.sun.star.beans import PropertyValue
def connect(port=2002, tries=60):
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    for i in range(tries):
        try:
            return resolver.resolve("uno:socket,host=localhost,port=%d;urp;StarOffice.ComponentContext" % port)
        except Exception:
            time.sleep(0.5)
    raise SystemExit("no connection")
def pv(n,v):
    p=PropertyValue(); p.Name=n; p.Value=v; return p
