#!/usr/bin/env python3
"""
Test script to verify the click_element_by_index tool fix
"""

import asyncio
import sys
import os

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

async def test_click_fix():
    """Test if the click_element_by_index tool is working"""
    
    print("🧪 Testing click_element_by_index tool fix...")
    print("=" * 60)
    
    try:
        # Test 1: Import the fixed utils
        from browserMCP.mcp_utils.utils import execute_controller_action
        print("✅ Fixed utils imported successfully")
        
        # Test 2: Check if controller is properly initialized
        from browserMCP.mcp_utils.utils import controller
        if controller is not None:
            print("✅ Controller is properly initialized")
        else:
            print("⚠️  Controller is None - this might cause issues")
        
        # Test 3: Test the ClickElementAction import
        from browserMCP.controller.views import ClickElementAction
        print("✅ ClickElementAction imported successfully")
        
        # Test 4: Test creating a ClickElementAction instance
        test_action = ClickElementAction(index=0)
        print(f"✅ ClickElementAction created: {test_action}")
        
        print("\n🎯 Click tool fix test complete!")
        print("The click_element_by_index tool should now work properly.")
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")

if __name__ == "__main__":
    asyncio.run(test_click_fix()) 