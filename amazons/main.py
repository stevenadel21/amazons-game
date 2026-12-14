"""Browser entry point for the Amazons game (pygbag / CPython-WASM).

pygbag needs an async main loop; amazons_ui_animated.main_async() is the same
loop the desktop build runs, so the browser and the desktop play identically.
"""

import asyncio

from amazons_ui_animated import main_async

asyncio.run(main_async())
