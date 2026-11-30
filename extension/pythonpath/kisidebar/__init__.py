"""KI-Sidebar für LibreOffice.

Dieses Paket enthält die gesamte Logik der Erweiterung. Die Module
``config``, ``providers``, ``keystore``, ``templates`` und ``httpclient``
kommen ohne UNO aus und lassen sich daher auch außerhalb von LibreOffice
testen. ``document``, ``panel`` und ``settings_dialog`` benötigen UNO.
"""

VERSION = "0.1.0"
EXTENSION_ID = "de.riefenstahl.ki-sidebar"
