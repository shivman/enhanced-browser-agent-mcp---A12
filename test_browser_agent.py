#!/usr/bin/env python3
"""
Simple test script for BrowserAgent functionality
"""

import asyncio
import sys
import os

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

async def test_browser_agent():
    """Test the BrowserAgent with a sample query"""
    
    # Test query for browser automation
    test_query = "Find and fill a contact form on https://example.com with name: John Doe, email: john@example.com, message: Hello World"
    
    print("🧪 Testing BrowserAgent with query:")
    print(f"Query: {test_query}")
    print("\n" + "="*60)
    
    try:
        # Import and test the BrowserAgent
        from browser.browser_agent import BrowserAgent, build_browser_input
        
        print("✅ BrowserAgent imported successfully")
        
        # Create BrowserAgent instance
        browser_agent = BrowserAgent("prompts/browser_prompt.txt")
        print("✅ BrowserAgent instance created successfully")
        
        # Test the build_browser_input function
        try:
            browser_input = build_browser_input(test_query, {}, {})
            print("✅ build_browser_input function works")
        except Exception as e:
            print(f"⚠️  build_browser_input function issue: {e}")
        
        print("\n🎯 BrowserAgent is ready for testing!")
        print("You can now run the main application and test with browser automation queries.")
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("Make sure all dependencies are installed and the BrowserAgent is properly implemented.")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")

if __name__ == "__main__":
    print("🚀 Starting BrowserAgent Test...")
    asyncio.run(test_browser_agent()) 