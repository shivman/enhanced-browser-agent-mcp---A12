#!/usr/bin/env python3
"""
Test script to debug what's happening to the ActionResult object
"""

import asyncio
import sys
import os

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

async def test_action_result_debug():
    """Test what happens to ActionResult objects"""
    
    print("🧪 Testing ActionResult object behavior...")
    print("=" * 60)
    
    try:
        # Test 1: Import the ActionResult class
        from browserMCP.agent.views import ActionResult
        print("✅ ActionResult imported successfully")
        
        # Test 2: Create an ActionResult object
        test_result = ActionResult(
            extracted_content="Test content",
            include_in_memory=True,
            page_state={"test": "data"}
        )
        print("✅ ActionResult created successfully")
        
        # Test 3: Check the object type and attributes
        print(f"Type: {type(test_result)}")
        print(f"Has page_state: {hasattr(test_result, 'page_state')}")
        print(f"page_state value: {test_result.page_state}")
        print(f"extracted_content: {test_result.extracted_content}")
        
        # Test 4: Check if there's a __str__ method
        if hasattr(test_result, '__str__'):
            print(f"Has __str__ method: {test_result.__str__}")
            # Check if it's the default or custom
            str_method = test_result.__str__
            if 'bound method' in str(str_method):
                print("✅ Using default __str__ method")
            else:
                print("⚠️ Custom __str__ method detected")
        else:
            print("❌ No __str__ method found")
        
        # Test 5: Test string conversion
        str_result = str(test_result)
        print(f"String conversion result: {str_result}")
        print(f"String result type: {type(str_result)}")
        
        # Test 6: Test if the string contains the expected data
        if "Test content" in str_result:
            print("✅ String contains extracted_content")
        else:
            print("❌ String does not contain extracted_content")
            
        if "test" in str_result:
            print("✅ String contains page_state data")
        else:
            print("❌ String does not contain page_state data")
        
        # Test 7: Check if we can still access the object after string conversion
        print(f"Original object page_state: {test_result.page_state}")
        print(f"Original object extracted_content: {test_result.extracted_content}")
        
        print("\n🎉 ActionResult debug test completed.")
        return True
        
    except Exception as e:
        print(f"❌ Test failed with error: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = asyncio.run(test_action_result_debug())
    sys.exit(0 if success else 1)
