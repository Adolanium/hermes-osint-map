"""OSINT Map for Hermes Agent.

A live globe of public situational-awareness feeds for Hermes Desktop, plus agent tools over the
same data. Layers live in osintmap/layers.py (parsers in parsers.py, GDELT in gdelt.py), panels in
panels.py, recon lookups in recon.py, shared HTTP/caching/SSRF guard in http.py, and the tool
schemas and handlers in tools.py. The Desktop page reads the routes in dashboard/plugin_api.py.
"""

from __future__ import annotations

from hermes_sdk import Plugin, SetupContext

from .osintmap import feeds, panels
from .osintmap.sdk_tools import declare
from .osintmap.tools import EMOJI, HANDLERS, SCHEMAS, TOOLSET, bind_state

__version__ = "0.5.2"

plugin = Plugin()

for _name, _handler in HANDLERS.items():
    declare(plugin, SCHEMAS[_name], _handler, toolset=TOOLSET, emoji=EMOJI.get(_name, "🌍"))


@plugin.setup
def _setup(ctx: SetupContext) -> None:
    """Hermes loads this package once per profile, so these belong to the profile being set up."""
    # The "Operator feeds" layer reads the plugin's own "feeds" setting on every fetch.
    feeds.use_settings(ctx.services.settings.get)
    panels.use_secrets(ctx.services.secrets.get)
    # Watches remember what they already reported in Hermes's own plugin state.
    bind_state(ctx.services.state)
