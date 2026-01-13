"""
NoneBot Plugin Entry Point
"""

from nonebot import get_plugin_config
from nonebot.plugin import PluginMetadata

__plugin_meta__ = PluginMetadata(
    name="Enterprise Support Agent",
    description="LLM-powered human-in-the-loop customer service framework",
    usage="Automatically responds to group messages and provides technical support",
)
