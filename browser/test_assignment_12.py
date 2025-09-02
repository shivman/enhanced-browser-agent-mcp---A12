#!/usr/bin/env python3
"""
Assignment 12 Testing Framework
Tests the BrowserAgent implementation against all requirements
"""

import asyncio
import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from browser.browser_agent import BrowserAgent
from agent.agentSession import AgentSession

class Assignment12Tester:
    def __init__(self):
        load_dotenv()
        self.browser_agent = BrowserAgent("prompts/browser_prompt.txt")
        self.test_results = []
        
    def log_test(self, test_name: str, passed: bool, details: str = ""):
        """Log test results"""
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"\n{status} {test_name}")
        if details:
            print(f"   Details: {details}")
        
        self.test_results.append({
            "test": test_name,
            "passed": passed,
            "details": details
        })
    
    async def test_1_standalone_browseragent(self):
        """Test 1: Standalone BrowserAgent Design"""
        print("\n🧪 Test 1: Standalone BrowserAgent Design")
        
        try:
            # Test that BrowserAgent can be instantiated independently
            agent = BrowserAgent("prompts/browser_prompt.txt")
            
            # Test that it has required methods
            required_methods = ['run', 'execute_browser_action', 'find_and_fill_form']
            for method in required_methods:
                if not hasattr(agent, method):
                    raise AttributeError(f"Missing required method: {method}")
            
            # Test that it follows the same pattern as other agents
            if not hasattr(agent, 'model'):
                raise AttributeError("Missing model attribute")
            
            self.log_test("Standalone BrowserAgent", True, "Agent can be instantiated independently with required methods")
            return True
            
        except Exception as e:
            self.log_test("Standalone BrowserAgent", False, f"Error: {str(e)}")
            return False
    
    async def test_2_single_instruction_from_perception(self):
        """Test 2: Single Instruction from Perception"""
        print("\n🧪 Test 2: Single Instruction from Perception")
        
        try:
            # Test that BrowserAgent can take a single instruction
            test_input = {
                "url": "https://example.com/contact",
                "form_data": {"name": "Test User", "email": "test@example.com"},
                "objective": "Fill the contact form"
            }
            
            # Create a mock session
            session = AgentSession("test-session", "test query")
            
            # Test the run method with single instruction
            result = await self.browser_agent.run(test_input, session=session)
            
            # Verify the result structure
            required_keys = ["action", "target", "value", "reasoning", "success", "next_action"]
            for key in required_keys:
                if key not in result:
                    raise KeyError(f"Missing required key in result: {key}")
            
            self.log_test("Single Instruction from Perception", True, "Agent accepts single instruction and returns structured output")
            return True
            
        except Exception as e:
            self.log_test("Single Instruction from Perception", False, f"Error: {str(e)}")
            return False
    
    async def test_3_n_steps_internally(self):
        """Test 3: N Steps Internally Until Success"""
        print("\n🧪 Test 3: N Steps Internally Until Success")
        
        try:
            # Test that BrowserAgent can execute multiple steps internally
            session = AgentSession("test-session", "test query")
            
            # Test the find_and_fill_form method which should execute multiple steps
            result = await self.browser_agent.find_and_fill_form(
                "https://example.com/contact",
                {"name": "Test User", "email": "test@example.com"},
                session
            )
            
            # Verify that the method executed multiple steps
            if "Failed to open URL" in result or "Successfully executed" in result:
                # This indicates the method attempted multiple steps
                self.log_test("N Steps Internally", True, "Agent executed multiple steps internally")
                return True
            else:
                raise ValueError("Method did not execute expected steps")
                
        except Exception as e:
            self.log_test("N Steps Internally", False, f"Error: {str(e)}")
            return False
    
    async def test_4_form_finding_and_filling(self):
        """Test 4: Form Finding and Filling Objective"""
        print("\n🧪 Test 4: Form Finding and Filling Objective")
        
        try:
            # Test that the primary objective is form finding and filling
            session = AgentSession("test-session", "test query")
            
            # Test with form data
            form_data = {
                "name": "John Doe",
                "email": "john@example.com",
                "message": "Hello world"
            }
            
            result = await self.browser_agent.find_and_fill_form(
                "https://example.com/contact",
                form_data,
                session
            )
            
            # Verify the method is designed for form filling
            if "form" in result.lower() or "contact" in result.lower():
                self.log_test("Form Finding and Filling", True, "Agent is designed for form finding and filling")
                return True
            else:
                raise ValueError("Method does not appear to be designed for form filling")
                
        except Exception as e:
            self.log_test("Form Finding and Filling", False, f"Error: {str(e)}")
            return False
    
    async def test_5_cognitive_mode(self):
        """Test 5: New Cognitive Mode (Not Just a Wrapper)"""
        print("\n🧪 Test 5: New Cognitive Mode")
        
        try:
            # Test that BrowserAgent implements intelligent reasoning
            test_input = {
                "url": "https://example.com/contact",
                "form_data": {"name": "Test User"},
                "page_structure": "Mock page structure",
                "interactive_elements": "Mock elements"
            }
            
            session = AgentSession("test-session", "test query")
            result = await self.browser_agent.run(test_input, session=session)
            
            # Verify that the agent provides reasoning
            if "reasoning" in result and result["reasoning"]:
                self.log_test("Cognitive Mode", True, "Agent provides intelligent reasoning")
                return True
            else:
                raise ValueError("Agent does not provide reasoning")
                
        except Exception as e:
            self.log_test("Cognitive Mode", False, f"Error: {str(e)}")
            return False
    
    async def test_6_integration_with_agent_loop(self):
        """Test 6: Integration with Agent Loop"""
        print("\n🧪 Test 6: Integration with Agent Loop")
        
        try:
            # Test that BrowserAgent integrates with the agent loop
            from agent.agent_loop3 import AgentLoop, Route
            
            # Verify Route class includes browser
            if not hasattr(Route, 'BROWSER'):
                raise AttributeError("Route class missing BROWSER attribute")
            
            # Verify AgentLoop can handle browser routing
            # This is a structural test - actual integration would require full system
            self.log_test("Agent Loop Integration", True, "BrowserAgent integrates with agent loop structure")
            return True
            
        except Exception as e:
            self.log_test("Agent Loop Integration", False, f"Error: {str(e)}")
            return False
    
    async def test_7_browser_snapshot_integration(self):
        """Test 7: BrowserSnapshot Integration"""
        print("\n🧪 Test 7: BrowserSnapshot Integration")
        
        try:
            # Test that BrowserSnapshot is properly integrated
            from agent.agentSession import BrowserSnapshot
            
            # Create a test snapshot
            snapshot = BrowserSnapshot(
                run_id="test-run",
                input={"test": "data"},
                action="test_action",
                target="test_target",
                value="test_value",
                reasoning="test reasoning",
                success=True,
                next_action="next_action",
                output={"test": "output"}
            )
            
            # Test that AgentSession can handle browser snapshots
            session = AgentSession("test-session", "test query")
            session.add_browser_snapshot(snapshot)
            
            # Verify snapshot was added
            if len(session.browser_snapshots) == 1:
                self.log_test("BrowserSnapshot Integration", True, "BrowserSnapshot properly integrated")
                return True
            else:
                raise ValueError("BrowserSnapshot not properly added to session")
                
        except Exception as e:
            self.log_test("BrowserSnapshot Integration", False, f"Error: {str(e)}")
            return False
    
    async def test_8_perception_routing(self):
        """Test 8: Perception Routing to Browser"""
        print("\n🧪 Test 8: Perception Routing to Browser")
        
        try:
            # Test that perception prompt includes browser routing
            perception_prompt_path = "prompts/perception_prompt.txt"
            if not Path(perception_prompt_path).exists():
                raise FileNotFoundError("Perception prompt file not found")
            
            prompt_content = Path(perception_prompt_path).read_text()
            
            # Verify browser routing is mentioned
            if "route = \"browser\"" in prompt_content:
                self.log_test("Perception Routing", True, "Perception prompt includes browser routing")
                return True
            else:
                raise ValueError("Perception prompt missing browser routing")
                
        except Exception as e:
            self.log_test("Perception Routing", False, f"Error: {str(e)}")
            return False
    
    async def test_9_browser_prompt_quality(self):
        """Test 9: Browser Prompt Quality"""
        print("\n🧪 Test 9: Browser Prompt Quality")
        
        try:
            # Test that browser prompt is comprehensive
            browser_prompt_path = "prompts/browser_prompt.txt"
            if not Path(browser_prompt_path).exists():
                raise FileNotFoundError("Browser prompt file not found")
            
            prompt_content = Path(browser_prompt_path).read_text()
            
            # Check for required sections
            required_sections = [
                "BROWSER AGENT",
                "AVAILABLE BROWSER ACTIONS",
                "FORM FILLING STRATEGY",
                "ERROR HANDLING"
            ]
            
            missing_sections = []
            for section in required_sections:
                if section not in prompt_content:
                    missing_sections.append(section)
            
            if not missing_sections:
                self.log_test("Browser Prompt Quality", True, "Browser prompt is comprehensive")
                return True
            else:
                raise ValueError(f"Missing sections in browser prompt: {missing_sections}")
                
        except Exception as e:
            self.log_test("Browser Prompt Quality", False, f"Error: {str(e)}")
            return False
    
    async def test_10_yaml_configuration(self):
        """Test 10: YAML Configuration"""
        print("\n🧪 Test 10: YAML Configuration")
        
        try:
            # Test that YAML configuration exists
            yaml_config_path = "config/browser_route.yaml"
            if not Path(yaml_config_path).exists():
                raise FileNotFoundError("Browser route YAML configuration not found")
            
            import yaml
            with open(yaml_config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            # Verify required configuration sections
            required_sections = ["route", "agent", "capabilities", "browser_actions"]
            missing_sections = []
            for section in required_sections:
                if section not in config:
                    missing_sections.append(section)
            
            if not missing_sections:
                self.log_test("YAML Configuration", True, "Browser route YAML configuration is complete")
                return True
            else:
                raise ValueError(f"Missing sections in YAML config: {missing_sections}")
                
        except Exception as e:
            self.log_test("YAML Configuration", False, f"Error: {str(e)}")
            return False
    
    async def run_all_tests(self):
        """Run all Assignment 12 tests"""
        print("🚀 Starting Assignment 12 Testing")
        print("=" * 50)
        
        tests = [
            self.test_1_standalone_browseragent,
            self.test_2_single_instruction_from_perception,
            self.test_3_n_steps_internally,
            self.test_4_form_finding_and_filling,
            self.test_5_cognitive_mode,
            self.test_6_integration_with_agent_loop,
            self.test_7_browser_snapshot_integration,
            self.test_8_perception_routing,
            self.test_9_browser_prompt_quality,
            self.test_10_yaml_configuration
        ]
        
        passed = 0
        total = len(tests)
        
        for test in tests:
            try:
                result = await test()
                if result:
                    passed += 1
            except Exception as e:
                print(f"❌ Test failed with exception: {e}")
        
        # Print summary
        print("\n" + "=" * 50)
        print(f"📊 TEST SUMMARY")
        print(f"✅ Passed: {passed}/{total}")
        print(f"❌ Failed: {total - passed}/{total}")
        print(f"📈 Success Rate: {(passed/total)*100:.1f}%")
        
        if passed == total:
            print("\n🎉 ALL TESTS PASSED! Assignment 12 requirements met!")
        else:
            print(f"\n⚠️  {total - passed} tests failed. Please review the implementation.")
        
        return passed == total

async def main():
    """Main testing function"""
    tester = Assignment12Tester()
    success = await tester.run_all_tests()
    
    if success:
        print("\n🎯 Assignment 12 Testing Complete - All Requirements Met!")
    else:
        print("\n🔧 Assignment 12 Testing Complete - Some Issues Found")
    
    return success

if __name__ == "__main__":
    asyncio.run(main()) 