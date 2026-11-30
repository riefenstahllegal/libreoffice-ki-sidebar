"""UNO-Einstiegspunkt der KI-Sidebar.

* ``SidebarFactory`` erzeugt das Panel, wenn LibreOffice die Sidebar aufbaut.
* ``Commands`` reagiert auf die Menüeinträge unter „Extras › KI-Assistent“.

Die eigentliche Logik liegt im Paket ``kisidebar`` (Ordner ``pythonpath``),
den LibreOffice automatisch in den Python-Suchpfad aufnimmt.
"""

import traceback

import unohelper
from com.sun.star.lang import XServiceInfo
from com.sun.star.task import XJobExecutor
from com.sun.star.ui import XUIElementFactory

FACTORY_IMPL = "de.riefenstahl.ki.SidebarFactory"
COMMANDS_IMPL = "de.riefenstahl.ki.Commands"
DECK_ID = "KISidebarDeck"


def _log_exception(ctx, where):
    try:
        from kisidebar import app, log
        app.get(ctx)
        log.get().error("%s:\n%s", where, traceback.format_exc())
    except Exception:
        traceback.print_exc()


class SidebarFactory(unohelper.Base, XUIElementFactory, XServiceInfo):
    def __init__(self, ctx):
        self.ctx = ctx

    def createUIElement(self, url, args):
        parent = frame = None
        for arg in args:
            if arg.Name == "ParentWindow":
                parent = arg.Value
            elif arg.Name == "Frame":
                frame = arg.Value
        if parent is None:
            from com.sun.star.lang import IllegalArgumentException
            raise IllegalArgumentException("ParentWindow fehlt", self, 0)
        try:
            from kisidebar.panel import KIPanel
            return KIPanel(self.ctx, frame, parent, url)
        except Exception:
            _log_exception(self.ctx, "Panel konnte nicht erstellt werden")
            raise

    def getImplementationName(self):
        return FACTORY_IMPL

    def supportsService(self, name):
        return name in self.getSupportedServiceNames()

    def getSupportedServiceNames(self):
        return (FACTORY_IMPL,)


class Commands(unohelper.Base, XJobExecutor, XServiceInfo):
    """Menübefehle: ``settings`` und ``sidebar``."""

    def __init__(self, ctx):
        self.ctx = ctx

    def trigger(self, arg):
        try:
            desktop = self.ctx.ServiceManager.createInstanceWithContext(
                "com.sun.star.frame.Desktop", self.ctx)
            frame = desktop.getCurrentFrame()
            if arg == "settings":
                from kisidebar import app, settings_dialog
                parent = frame.getContainerWindow() if frame else None
                settings_dialog.show(self.ctx, app.get(self.ctx), parent)
            elif arg == "sidebar" and frame is not None:
                show_deck(frame.getController())
        except Exception:
            _log_exception(self.ctx, "Befehl %s" % arg)

    def getImplementationName(self):
        return COMMANDS_IMPL

    def supportsService(self, name):
        return name in self.getSupportedServiceNames()

    def getSupportedServiceNames(self):
        return (COMMANDS_IMPL,)


def show_deck(controller):
    sidebar = controller.getSidebar()
    sidebar.setVisible(True)
    decks = sidebar.getDecks()
    if decks.hasByName(DECK_ID):
        deck = decks.getByName(DECK_ID)
        deck.activate(True)


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(SidebarFactory, FACTORY_IMPL, (FACTORY_IMPL,))
g_ImplementationHelper.addImplementation(Commands, COMMANDS_IMPL, (COMMANDS_IMPL,))
