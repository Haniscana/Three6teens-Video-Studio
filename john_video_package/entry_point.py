#!/usr/bin/env python3
import asyncio
import sys
from john_video_package.__main__ import main as async_main

def cli_main():
    """Synchronous CLI entry point"""
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        print("\n⏹️ Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    cli_main()