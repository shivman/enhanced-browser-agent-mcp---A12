import asyncio
import os
from dotenv import load_dotenv
from browser_agent import BrowserAgent

async def test_browser_agent():
    """Test the BrowserAgent functionality"""
    load_dotenv()
    
    # Initialize the browser agent
    browser_agent = BrowserAgent("prompts/browser_prompt.txt")
    
    # Test input
    test_input = {
        "url": "https://example.com/contact",
        "form_data": {
            "name": "John Doe",
            "email": "john@example.com",
            "message": "Hello, this is a test message"
        },
        "objective": "Fill the contact form on the example website"
    }
    
    print("🧪 Testing BrowserAgent...")
    print(f"Input: {test_input}")
    
    try:
        # Test the run method
        result = await browser_agent.run(test_input)
        print(f"✅ BrowserAgent test result: {result}")
        
        # Test the find_and_fill_form method
        form_result = await browser_agent.find_and_fill_form(
            "https://example.com/contact",
            {"name": "Test User", "email": "test@example.com"},
            None  # No session for this test
        )
        print(f"✅ Form filling test result: {form_result}")
        
    except Exception as e:
        print(f"❌ BrowserAgent test failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_browser_agent()) 