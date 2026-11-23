"""Compatibility shim: settings live in the root package since T14.

``AgentSettings`` moved out of ``adapters`` so the public package can export it
without making every ``application`` module depend on the adapters layer.
"""

from clinic_email_agent.config import AgentSettings, load_settings, render_config_doc

__all__ = ["AgentSettings", "load_settings", "render_config_doc"]
