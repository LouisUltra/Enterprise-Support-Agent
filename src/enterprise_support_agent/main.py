"""
Enterprise Support Agent Entry Point

Starts the NoneBot bot instance
"""

import nonebot
from nonebot.adapters.onebot.v11 import Adapter as OneBotV11Adapter

from .config import get_settings


def main():
    """Main entry function"""
    settings = get_settings()
    
    # Initialize NoneBot
    nonebot.init()
    
    # Register OneBot V11 adapter
    driver = nonebot.get_driver()
    driver.register_adapter(OneBotV11Adapter)
    
    # Load plugins
    nonebot.load_plugin("enterprise_support_agent.bot.plugins.customer_service")
    
    # Run
    nonebot.run()


if __name__ == "__main__":
    main()
