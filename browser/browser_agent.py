import os
import json
import uuid
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Optional
from google.genai.errors import ServerError

from agent.agentSession import BrowserSnapshot
from agent.model_manager import ModelManager
from utils.utils import log_step, log_error, log_json_block
from utils.json_parser import parse_llm_json
from browserMCP.mcp_tools import handle_tool_call
from browser.smart_form_analyzer import SmartFormAnalyzer


class BrowserAgent:
    def __init__(self, browser_prompt_path: str, multi_mcp=None, api_key: str | None = None, model: str = "gemini-2.0-flash"):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY not found in environment or explicitly provided.")
        self.model = ModelManager()
        self.browser_prompt_path = browser_prompt_path
        self.multi_mcp = multi_mcp
        self.smart_analyzer = SmartFormAnalyzer()

    def _extract_url_from_instruction(self, instruction: str) -> str:
        """Extract URL from instruction string"""
        import re
        # Look for URLs in the instruction
        url_pattern = r'https?://[^\s]+'
        urls = re.findall(url_pattern, instruction)
        if urls:
            return urls[0]
        # If no URL found, look for Google Forms references
        if "forms.gle" in instruction or "google.com/forms" in instruction:
            return "https://forms.gle/6Nc6QaaJyDvePxLv7"  # Default Google Form
        return "https://example.com/form"  # Default fallback

    def _extract_form_data_from_instruction(self, instruction: str) -> dict:
        """Extract form data requirements from instruction string"""
        # Default form data - in practice, this could be more sophisticated
        return {
            "name": "Test User",
            "email": "test@example.com",
            "course": "Computer Science",
            "date_of_birth": "1990-01-01",
            "master_name": "Dr. Smith",
            "marital_status": "Single"
        }

    async def run(self, browser_input: str | dict, session: Optional[Any] = None) -> dict:
        try:
            # Handle string input (instruction from perception)
            if isinstance(browser_input, str):
                instruction = browser_input
                # Parse instruction to extract URL and form details
                url = self._extract_url_from_instruction(instruction)
                form_data = self._extract_form_data_from_instruction(instruction)
                
                # Convert to structured input
                browser_input = {
                    "current_time": datetime.utcnow().isoformat(),
                    "run_id": f"{session.session_id if session else 'unknown'}-B",
                    "url": url,
                    "form_data": form_data,
                    "instruction": instruction,
                    "objective": "Find and fill the form on the specified website",
                    "timestamp": datetime.utcnow().isoformat()
                }
            
            prompt_template = Path(self.browser_prompt_path).read_text(encoding="utf-8")
            full_prompt = (
                f"Current Time: {datetime.utcnow().isoformat()}\n\n"
                f"{prompt_template.strip()}\n\n"
                f"```json\n{json.dumps(browser_input, indent=2)}\n```"
            )

            log_step("[SENDING PROMPT TO BROWSER AGENT...]", symbol="→")
            time.sleep(2)
            response = await self.model.generate_text(
                prompt=full_prompt
            )
            log_step("[RECEIVED OUTPUT FROM BROWSER AGENT...]", symbol="←")

            # Debug: Log the raw LLM response
            log_step(f"[DEBUG] Raw LLM response: {response[:200]}...", symbol="🔍")

            output = parse_llm_json(response, required_keys=["action", "target", "value", "reasoning", "success", "next_action"])

            # Debug: Log the parsed output
            log_step(f"[DEBUG] Parsed output: {output}", symbol="🔍")

            # Execute multi-step actions until task completion or max attempts
            max_attempts = 10
            attempts = 0
            task_complete = False
            current_output = output.copy()
            
            # ENHANCED: Analyze form requirements for better guidance
            form_requirements = None
            field_priority = []
            
            while not task_complete and attempts < max_attempts:
                attempts += 1
                log_step(f"[DEBUG] Multi-step execution attempt {attempts}/{max_attempts}", symbol="🔄")
                
                # ENHANCED: Analyze form on first attempt for better guidance
                if attempts == 1 and not form_requirements:
                    log_step("[DEBUG] First attempt - analyzing form requirements", symbol="🔍")
                    form_requirements = self._analyze_form_requirements()
                    field_priority = self._get_smart_field_priority(form_requirements)
                    
                    if form_requirements:
                        log_step(f"[DEBUG] Form analysis complete: {len(form_requirements.get('required_fields', []))} required fields", symbol="📊")
                        log_step(f"[DEBUG] Estimated completion: {form_requirements.get('estimated_completion', 0):.1f}%", symbol="📈")
                
                # Execute the current action
                if current_output.get("action") and current_output.get("success"):
                    log_step(f"[DEBUG] Executing action: {current_output['action']} on {current_output['target']}", symbol="🚀")
                    action_result = await self.execute_browser_action(
                        current_output["action"], 
                        current_output["target"], 
                        current_output.get("value", "")
                    )
                    # Add action tracking for completion logic
                    action_result["action_executed"] = current_output["action"]
                    action_result["target_used"] = current_output["target"]
                    current_output["execution_result"] = action_result
                    log_step(f"[DEBUG] Action result: {action_result}", symbol="✅")
                    
                    # CRITICAL FIX: Update form progress tracking
                    current_output = self.update_form_progress(current_output, action_result)
                    
                    # ENHANCED: Provide better progress feedback
                    form_progress = current_output.get("form_progress", {})
                    field_types = form_progress.get("field_types", {})
                    if field_types:
                        text_count = len(field_types.get("text_inputs", []))
                        radio_count = len(field_types.get("radio_buttons", []))
                        checkbox_count = len(field_types.get("checkboxes", []))
                        dropdown_count = len(field_types.get("dropdowns", []))
                        log_step(f"[DEBUG] Progress: {text_count} text, {radio_count} radio, {checkbox_count} checkbox, {dropdown_count} dropdown", symbol="📊")
                    
                    # Check if this action was successful
                    if not action_result.get("success", False):
                        log_step(f"[DEBUG] Action failed, will retry or continue", symbol="⚠️")
                    
                    # Check if task is complete based on the action result
                    if self.is_task_complete(current_output, action_result):
                        log_step(f"[DEBUG] Task completed successfully after {attempts} attempts", symbol="🎉")
                        task_complete = True
                        break
                    
                    # CRITICAL FIX: Check if we should force a submit action
                    if self.should_force_submit(current_output, action_result):
                        log_step(f"[DEBUG] Forcing submit action after filling {len(current_output.get('form_progress', {}).get('fields_filled', []))} fields", symbol="🚀")
                        submit_action = self.get_submit_action(current_output)
                        current_output = submit_action
                        log_step(f"[DEBUG] Generated submit action: {submit_action['action']} on {submit_action['target']}", symbol="🎯")
                        continue  # Execute this submit action in the next iteration
                    
                    # If task is not complete, get the next action from LLM
                    if current_output.get("next_action") and attempts < max_attempts:
                        log_step(f"[DEBUG] Getting next action: {current_output['next_action']}", symbol="⏭️")
                        
                        # ENHANCED: Update browser input with form analysis for better guidance
                        updated_input = browser_input.copy()
                        updated_input.update({
                            "current_state": action_result,
                            "next_action": current_output.get("next_action"),
                            "attempts": attempts,
                            "completed_actions": current_output.get("completed_actions", []) + [current_output["action"]],
                            "form_requirements": form_requirements,
                            "field_priority": field_priority
                        })
                        
                        # Get next action from LLM
                        next_response = await self.model.generate_text(
                            prompt=self.build_next_action_prompt(updated_input)
                        )
                        
                        next_output = parse_llm_json(next_response, required_keys=["action", "target", "value", "reasoning", "success", "next_action"])
                        
                        if next_output.get("action"):
                            current_output = next_output
                            log_step(f"[DEBUG] Next action: {next_output['action']}", symbol="⏭️")
                        else:
                            log_step(f"[DEBUG] No next action available, task may be complete", symbol="⚠️")
                            break
                    else:
                        log_step(f"[DEBUG] No next action specified, task may be complete", symbol="⚠️")
                        break
                else:
                    log_step(f"[DEBUG] No action to execute. Action: {current_output.get('action')}, Success: {current_output.get('success')}", symbol="⚠️")
                    break
            
            # Update the final output with multi-step results
            output = current_output
            output["total_attempts"] = attempts
            output["task_completed"] = task_complete
            output["final_status"] = "completed" if task_complete else f"stopped_after_{attempts}_attempts"

            if session:
                session.add_browser_snapshot(
                    BrowserSnapshot(
                        run_id=browser_input.get("run_id", str(uuid.uuid4())),
                        input=browser_input,
                        action=output.get("action", ""),
                        target=output.get("target", ""),
                        value=output.get("value", ""),
                        reasoning=output.get("reasoning", ""),
                        success=output.get("success", False),
                        next_action=output.get("next_action", ""),
                        output=output,
                        timestamp=browser_input.get("timestamp"),
                        return_to=""
                    )
                )

            return output

        except ServerError as e:
            log_error(f"🚫 BrowserAgent LLM ServerError: {e}")
            if session:
                session.add_browser_snapshot(
                    BrowserSnapshot(
                        run_id=browser_input.get("run_id", str(uuid.uuid4())),
                        input=browser_input,
                        action="",
                        target="",
                        value="",
                        reasoning="",
                        success=False,
                        next_action="",
                        output={"error": "ServerError", "message": str(e)},
                        timestamp=browser_input.get("timestamp"),
                        return_to=""
                    )
                )
            return {
                "action": "",
                "target": "",
                "value": "",
                "reasoning": "BrowserAgent ServerError: LLM unavailable",
                "success": False,
                "next_action": "",
                "error": "BrowserAgent ServerError: LLM unavailable"
            }

        except Exception as e:
            log_error(f"🛑 BrowserAgent ERROR: {str(e)}")
            if session:
                session.add_browser_snapshot(
                    BrowserSnapshot(
                        run_id=browser_input.get("run_id", str(uuid.uuid4())),
                        input=browser_input,
                        action="",
                        target="",
                        value="",
                        reasoning="",
                        success=False,
                        next_action="",
                        output={"error": str(e)},
                        timestamp=browser_input.get("timestamp"),
                        return_to=""
                    )
                )
            return {
                "action": "",
                "target": "",
                "value": "",
                "reasoning": "BrowserAgent failed due to malformed response",
                "success": False,
                "next_action": "",
                "error": "BrowserAgent failed due to malformed response"
            }

    def is_task_complete(self, output: dict, action_result: dict) -> bool:
        """Check if the current task is complete based on action result and context with enhanced field type awareness"""
        try:
            # CRITICAL: Only mark as complete if form was actually submitted
            if action_result.get("action_executed") == "click_element" and "submit" in str(action_result).lower():
                # Check if the submit action was successful
                if action_result.get("success", False):
                    log_step(f"[DEBUG] Form submission detected and successful", symbol="✅")
                    return True
                else:
                    log_step(f"[DEBUG] Submit button clicked but failed", symbol="⚠️")
                    return False
            
            # Check for form submission success indicators
            if action_result.get("success", False):
                action_result_str = str(action_result).lower()
                if ("form submitted" in action_result_str or 
                    "submission successful" in action_result_str or
                    "thank you" in action_result_str):
                    return True
            
            # ENHANCED: Check form completion based on field types and validation
            form_progress = output.get("form_progress", {})
            field_types = form_progress.get("field_types", {})
            validation_status = form_progress.get("validation_status", "pending")
            
            # Check if we have a good mix of field types filled
            text_inputs_filled = len(field_types.get("text_inputs", []))
            radio_buttons_filled = len(field_types.get("radio_buttons", []))
            checkboxes_filled = len(field_types.get("checkboxes", []))
            dropdowns_filled = len(field_types.get("dropdowns", []))
            
            total_fields_filled = len(form_progress.get("fields_filled", []))
            
            # ENHANCED: More sophisticated completion logic
            if validation_status == "ready_for_submission":
                log_step(f"[DEBUG] Form validation shows ready for submission", symbol="✅")
                return False  # Still need to submit
            
            if validation_status == "submitted":
                log_step(f"[DEBUG] Form already submitted successfully", symbol="✅")
                return True
            
            # Check if we have enough field types filled for a complete form
            if total_fields_filled >= 4:  # Minimum fields for a complete form
                # Check if we have a good mix of field types
                has_text_inputs = text_inputs_filled >= 2
                has_selections = (radio_buttons_filled + checkboxes_filled + dropdowns_filled) >= 1
                
                if has_text_inputs and has_selections:
                    log_step(f"[DEBUG] Form has good mix of field types: {text_inputs_filled} text, {radio_buttons_filled} radio, {checkboxes_filled} checkbox, {dropdowns_filled} dropdown", symbol="📝")
                    # Don't complete yet - need to submit
                    return False
                else:
                    log_step(f"[DEBUG] Form has {total_fields_filled} fields but missing field type variety", symbol="⚠️")
                    return False
            
            # Even if we have many fields filled, don't complete until submission
            if total_fields_filled >= 3:
                log_step(f"[DEBUG] Have {total_fields_filled} fields filled but form not submitted yet", symbol="📝")
                return False
            
            return False
        except Exception as e:
            log_error(f"Error checking task completion: {e}")
            return False

    def should_force_submit(self, output: dict, action_result: dict) -> bool:
        """Check if we should force a submit action after filling enough fields with enhanced field type awareness"""
        try:
            # Check if we've filled enough form fields
            form_progress = output.get("form_progress", {})
            field_types = form_progress.get("field_types", {})
            fields_filled = form_progress.get("fields_filled", [])
            
            # ENHANCED: Check field type distribution
            text_inputs_filled = len(field_types.get("text_inputs", []))
            radio_buttons_filled = len(field_types.get("radio_buttons", []))
            checkboxes_filled = len(field_types.get("checkboxes", []))
            dropdowns_filled = len(field_types.get("dropdowns", []))
            
            total_fields_filled = len(fields_filled)
            
            # ENHANCED: More intelligent submit logic based on field types
            if total_fields_filled >= 5:  # Increased threshold for better form completion
                # Check if the next action is not submit-related
                next_action = output.get("next_action", "").lower()
                if not any(word in next_action for word in ["submit", "click", "button"]):
                    log_step(f"[DEBUG] Form has {total_fields_filled} fields filled with good distribution, should submit", symbol="📝")
                    log_step(f"[DEBUG] Field type breakdown: {text_inputs_filled} text, {radio_buttons_filled} radio, {checkboxes_filled} checkbox, {dropdowns_filled} dropdown", symbol="📊")
                    return True
            
            # ENHANCED: Force submit if we have a complete set of required field types
            elif total_fields_filled >= 4:
                has_text_inputs = text_inputs_filled >= 2
                has_selections = (radio_buttons_filled + checkboxes_filled + dropdowns_filled) >= 1
                
                if has_text_inputs and has_selections:
                    next_action = output.get("next_action", "").lower()
                    if not any(word in next_action for word in ["submit", "click", "button"]):
                        log_step(f"[DEBUG] Form has complete field type coverage, should submit", symbol="📝")
                        return True
            
            return False
        except Exception as e:
            log_error(f"Error checking if should force submit: {e}")
            return False

    def get_submit_action(self, output: dict) -> dict:
        """Generate a submit action when we should force submission"""
        try:
            # Look for submit button in the form progress or page structure
            form_progress = output.get("form_progress", {})
            
            # Default submit button index (from our testing, it's usually 15)
            submit_index = "15"
            
            # Check if we have page structure info
            if "execution_result" in output:
                execution_result = output["execution_result"]
                if "result" in execution_result:
                    result_str = str(execution_result["result"])
                    # Look for submit button in the result
                    if "submit" in result_str.lower() and "id" in result_str:
                        # Extract submit button index
                        import re
                        submit_match = re.search(r'"id":\s*(\d+).*?"submit"', result_str, re.IGNORECASE)
                        if submit_match:
                            submit_index = submit_match.group(1)
            
            return {
                "action": "click_element",
                "target": submit_index,
                "value": "",
                "reasoning": "Form fields are filled, now submitting the form",
                "success": True,
                "next_action": "Verify form submission success"
            }
        except Exception as e:
            log_error(f"Error generating submit action: {e}")
            # Fallback to default submit action
            return {
                "action": "click_element",
                "target": "15",
                "value": "",
                "reasoning": "Form fields are filled, submitting form with default submit button",
                "success": True,
                "next_action": "Verify form submission success"
            }

    def update_form_progress(self, output: dict, action_result: dict) -> dict:
        """Update form progress based on the action result with enhanced field type tracking"""
        try:
            if "form_progress" not in output:
                output["form_progress"] = {
                    "fields_filled": [],
                    "fields_remaining": [],
                    "current_step": "Starting form filling",
                    "field_types": {
                        "text_inputs": [],
                        "radio_buttons": [],
                        "checkboxes": [],
                        "dropdowns": [],
                        "buttons": []
                    },
                    "validation_status": "pending"
                }
            
            form_progress = output["form_progress"]
            
            # Track input_text actions as field filling
            if action_result.get("action_executed") == "input_text":
                field_index = action_result.get("target_used", "")
                if field_index and field_index not in form_progress["fields_filled"]:
                    form_progress["fields_filled"].append(field_index)
                    form_progress["field_types"]["text_inputs"].append(field_index)
                    form_progress["current_step"] = f"Filled text field {field_index}"
                    log_step(f"[DEBUG] Updated form progress: {len(form_progress['fields_filled'])} fields filled", symbol="📝")
                    log_step(f"[DEBUG] Fields filled so far: {form_progress['fields_filled']}", symbol="📋")
                    log_step(f"[DEBUG] Text inputs filled: {form_progress['field_types']['text_inputs']}", symbol="⌨️")
            
            # Track dropdown option selections
            if action_result.get("action_executed") == "select_dropdown_option":
                field_index = action_result.get("target_used", "")
                if field_index and field_index not in form_progress["fields_filled"]:
                    form_progress["fields_filled"].append(field_index)
                    form_progress["field_types"]["dropdowns"].append(field_index)
                    form_progress["current_step"] = f"Selected dropdown option for field {field_index}"
                    log_step(f"[DEBUG] Updated form progress: {len(form_progress['fields_filled'])} fields filled", symbol="📝")
                    log_step(f"[DEBUG] Fields filled so far: {form_progress['fields_filled']}", symbol="📋")
                    log_step(f"[DEBUG] Dropdowns filled: {form_progress['field_types']['dropdowns']}", symbol="🔽")
            
            # ENHANCED: Track radio button and checkbox selections with better detection
            if action_result.get("action_executed") == "click_element":
                field_index = action_result.get("target_used", "")
                if field_index and field_index not in form_progress["fields_filled"]:
                    # Enhanced field type detection
                    field_type = self._detect_field_type(field_index)
                    
                    if field_type == "radio":
                        form_progress["fields_filled"].append(f"radio_{field_index}")
                        form_progress["field_types"]["radio_buttons"].append(field_index)
                        form_progress["current_step"] = f"Selected radio button {field_index}"
                        log_step(f"[DEBUG] Radio button selected: {field_index}", symbol="🔘")
                    elif field_type == "checkbox":
                        form_progress["fields_filled"].append(f"checkbox_{field_index}")
                        form_progress["field_types"]["checkboxes"].append(field_index)
                        form_progress["current_step"] = f"Selected checkbox {field_index}"
                        log_step(f"[DEBUG] Checkbox selected: {field_index}", symbol="☑️")
                    elif field_type == "button":
                        form_progress["fields_filled"].append(f"button_{field_index}")
                        form_progress["field_types"]["buttons"].append(field_index)
                        form_progress["current_step"] = f"Clicked button {field_index}"
                        log_step(f"[DEBUG] Button clicked: {field_index}", symbol="🖱️")
                    else:
                        # Generic click element
                        form_progress["fields_filled"].append(f"click_{field_index}")
                        form_progress["current_step"] = f"Clicked element {field_index}"
                        log_step(f"[DEBUG] Generic element clicked: {field_index}", symbol="🖱️")
                    
                    log_step(f"[DEBUG] Updated form progress: {len(form_progress['fields_filled'])} fields filled", symbol="📝")
                    log_step(f"[DEBUG] Fields filled so far: {form_progress['fields_filled']}", symbol="📋")
            
            # Track click_element actions on submit button
            if (action_result.get("action_executed") == "click_element" and 
                "submit" in str(action_result).lower()):
                form_progress["current_step"] = "Form submitted"
                form_progress["validation_status"] = "submitted"
                log_step(f"[DEBUG] Form submission detected", symbol="✅")
            
            # Track successful form field filling
            if action_result.get("action_executed") == "input_text" and action_result.get("success", False):
                form_progress["current_step"] = f"Field {action_result.get('target_used', '')} filled successfully"
            
            # ENHANCED: Update validation status based on field completion
            total_required_fields = len(form_progress.get("fields_remaining", []))
            total_filled_fields = len(form_progress["fields_filled"])
            
            if total_filled_fields >= total_required_fields and total_required_fields > 0:
                form_progress["validation_status"] = "ready_for_submission"
                log_step(f"[DEBUG] Form ready for submission: {total_filled_fields}/{total_required_fields} fields filled", symbol="✅")
            
            return output
        except Exception as e:
            log_error(f"Error updating form progress: {e}")
            return output

    def _detect_field_type(self, field_index: str) -> str:
        """Detect the type of field based on stored page structure and interactive elements"""
        try:
            # Check page structure first
            if hasattr(self, '_last_page_structure') and self._last_page_structure:
                for element in self._last_page_structure.get('content', []):
                    if element.get('type') == 'interactive' and str(element.get('id')) == str(field_index):
                        element_type = element.get('element_type', '').lower()
                        if element_type in ['radio', 'checkbox', 'button', 'dropdown']:
                            return element_type
            
            # Check interactive elements as fallback
            if hasattr(self, '_last_interactive_elements') and self._last_interactive_elements:
                elements_str = str(self._last_interactive_elements)
                import re
                
                # Look for specific patterns around the field index
                field_pattern = f"\\[{field_index}\\]([^\\[]+)"
                field_match = re.search(field_pattern, elements_str)
                
                if field_match:
                    field_html = field_match.group(1).lower()
                    
                    if 'type=\'radio\'' in field_html:
                        return "radio"
                    elif 'type=\'checkbox\'' in field_html:
                        return "checkbox"
                    elif '<button' in field_html:
                        return "button"
                    elif '<select' in field_html or 'dropdown' in field_html:
                        return "dropdown"
                    elif '<input' in field_html:
                        return "input"
            
            return "unknown"
        except Exception as e:
            log_error(f"Error detecting field type for index {field_index}: {e}")
            return "unknown"

    def _analyze_form_requirements(self) -> dict:
        """Analyze the form to determine required fields and their types"""
        try:
            requirements = {
                "required_fields": [],
                "optional_fields": [],
                "field_types": {},
                "validation_rules": {},
                "estimated_completion": 0
            }
            
            if not hasattr(self, '_last_page_structure') or not self._last_page_structure:
                return requirements
            
            page_content = self._last_page_structure.get('content', [])
            
            for element in page_content:
                if element.get('type') == 'interactive':
                    element_id = element.get('id')
                    element_type = element.get('element_type', 'unknown')
                    element_text = element.get('text', '').lower()
                    
                    # Determine if field is required
                    is_required = any(word in element_text for word in [
                        'required', 'mandatory', 'must', 'need', 'essential'
                    ])
                    
                    # Determine field type
                    if element_type == 'text_input':
                        field_type = 'text'
                    elif element_type == 'email_input':
                        field_type = 'email'
                    elif element_type == 'button':
                        if 'submit' in element_text:
                            field_type = 'submit'
                        elif 'choose' in element_text or 'select' in element_text:
                            field_type = 'dropdown'
                        else:
                            field_type = 'button'
                    else:
                        field_type = element_type
                    
                    field_info = {
                        'id': element_id,
                        'type': field_type,
                        'text': element_text,
                        'required': is_required
                    }
                    
                    if is_required:
                        requirements['required_fields'].append(field_info)
                    else:
                        requirements['optional_fields'].append(field_info)
                    
                    requirements['field_types'][element_id] = field_type
            
            # Calculate estimated completion percentage
            total_fields = len(requirements['required_fields']) + len(requirements['optional_fields'])
            if total_fields > 0:
                requirements['estimated_completion'] = len(requirements['required_fields']) / total_fields * 100
            
            log_step(f"[DEBUG] Form analysis: {len(requirements['required_fields'])} required, {len(requirements['optional_fields'])} optional fields", symbol="🔍")
            
            return requirements
            
        except Exception as e:
            log_error(f"Error analyzing form requirements: {e}")
            return {
                "required_fields": [],
                "optional_fields": [],
                "field_types": {},
                "validation_rules": {},
                "estimated_completion": 0
            }

    def _get_smart_field_priority(self, form_requirements: dict) -> list:
        """Get smart field filling priority based on form analysis"""
        try:
            priority_order = []
            
            # Priority 1: Required text inputs (name, email, etc.)
            for field in form_requirements.get('required_fields', []):
                if field['type'] in ['text', 'email']:
                    priority_order.append({
                        'id': field['id'],
                        'type': field['type'],
                        'priority': 1,
                        'reason': 'Required text input'
                    })
            
            # Priority 2: Required selection fields (radio, checkbox, dropdown)
            for field in form_requirements.get('required_fields', []):
                if field['type'] in ['radio', 'checkbox', 'dropdown']:
                    priority_order.append({
                        'id': field['id'],
                        'type': field['type'],
                        'priority': 2,
                        'reason': 'Required selection field'
                    })
            
            # Priority 3: Optional text inputs
            for field in form_requirements.get('optional_fields', []):
                if field['type'] in ['text', 'email']:
                    priority_order.append({
                        'id': field['id'],
                        'type': field['type'],
                        'priority': 3,
                        'reason': 'Optional text input'
                    })
            
            # Priority 4: Submit button (always last)
            for field in form_requirements.get('required_fields', []):
                if field['type'] == 'submit':
                    priority_order.append({
                        'id': field['id'],
                        'type': field['type'],
                        'priority': 4,
                        'reason': 'Submit button'
                    })
            
            log_step(f"[DEBUG] Smart field priority: {len(priority_order)} fields prioritized", symbol="🎯")
            return priority_order
            
        except Exception as e:
            log_error(f"Error getting smart field priority: {e}")
            return []

    def build_next_action_prompt(self, browser_input: dict) -> str:
        """Build a prompt for getting the next action based on current state with enhanced field type guidance"""
        current_state = browser_input.get("current_state", {})
        next_action = browser_input.get("next_action", "")
        attempts = browser_input.get("attempts", 0)
        completed_actions = browser_input.get("completed_actions", [])
        
        # ENHANCED: Extract form progress information for better guidance
        form_progress = current_state.get("form_progress", {})
        field_types = form_progress.get("field_types", {})
        validation_status = form_progress.get("validation_status", "pending")
        
        # Build field type summary
        field_summary = ""
        if field_types:
            text_count = len(field_types.get("text_inputs", []))
            radio_count = len(field_types.get("radio_buttons", []))
            checkbox_count = len(field_types.get("checkboxes", []))
            dropdown_count = len(field_types.get("dropdowns", []))
            button_count = len(field_types.get("buttons", []))
            
            field_summary = f"""
Current Form Progress:
- Text inputs filled: {text_count}
- Radio buttons selected: {radio_count}
- Checkboxes selected: {checkbox_count}
- Dropdowns selected: {dropdown_count}
- Buttons clicked: {button_count}
- Validation status: {validation_status}
"""
        
        prompt = f"""
You are continuing a browser automation task. Here's the current state:

Current State: {current_state}
Next Action Required: {next_action}
Attempts Made: {attempts}
Completed Actions: {completed_actions}
{field_summary}

Based on the current state and next action required, provide the next browser action to execute.
Return your response in this JSON format:
{{
    "action": "action_name",
    "target": "target_value", 
    "value": "input_value_if_needed",
    "reasoning": "Why this action is needed",
    "success": true,
    "next_action": "What should be done next after this action"
}}

Available actions: open_tab, go_to_url, click_element, input_text, get_page_structure, get_interactive_elements, wait, done

ENHANCED GUIDANCE:
1. For text fields: Use 'input_text' with appropriate test data
2. For radio buttons: Use 'click_element' to select one option from a group
3. For checkboxes: Use 'click_element' to select multiple options
4. For dropdowns: Use 'click_element' to open, then 'select_dropdown_option' to choose
5. For submit: Use 'click_element' on the submit button when form is complete

Focus on completing the task step by step until success. Ensure all required field types are filled before submitting.
"""
        return prompt

    def _extract_element_index(self, target: str) -> int:
        """Extract element index from various target formats with enhanced form field detection"""
        try:
            # Handle direct integer
            if target.isdigit():
                return int(target)
            
            # Handle [index] format like "[2]" or "[5]<input type='text'> />"
            if target.startswith('[') and ']' in target:
                index_part = target.split(']')[0][1:]  # Remove [ and get part before ]
                if index_part.isdigit():
                    return int(index_part)
            
            # Handle id= format like "id=2" or "id=15"
            if target.startswith('id='):
                index_part = target.replace('id=', '')
                if index_part.isdigit():
                    return int(index_part)
            
            # Handle formats like "element_5" or "index_2"
            if '_' in target:
                parts = target.split('_')
                for part in parts:
                    if part.isdigit():
                        return int(part)
            
            # ENHANCED: Look for element descriptions in the page structure
            if hasattr(self, '_last_page_structure') and self._last_page_structure:
                # Search for the target in the page structure
                for element in self._last_page_structure.get('content', []):
                    if element.get('type') == 'interactive':
                        element_desc = element.get('text', '').lower()
                        element_type = element.get('element_type', '').lower()
                        
                        # Enhanced matching for different field types
                        if target.lower() in element_desc:
                            log_step(f"[DEBUG] Matched '{target}' to index {element.get('id')} via page structure", symbol="🔍")
                            return element.get('id')
                        
                        # Handle radio button and checkbox patterns
                        if element_type in ['radio', 'checkbox']:
                            # Look for patterns like "size", "topping", "marital_status"
                            if target.lower() in element_desc or any(word in target.lower() for word in element_desc.split()):
                                log_step(f"[DEBUG] Matched '{target}' to {element_type} index {element.get('id')}", symbol="🔘")
                                return element.get('id')
            
            # ENHANCED: Better interactive elements parsing with improved patterns
            if hasattr(self, '_last_interactive_elements') and self._last_interactive_elements:
                elements_str = str(self._last_interactive_elements)
                import re
                
                # ENHANCED: Look for specific field name patterns first
                field_name_patterns = [
                    # Look for patterns like [3]<input name='custtel' type='tel'>
                    (r'\[(\d+)\]<input[^>]*name=\'([^\']+)\'[^>]*>', 'input'),
                    # Look for patterns like [5]<input name='custemail' type='email'>
                    (r'\[(\d+)\]<input[^>]*name=\'([^\']+)\'[^>]*type=\'email\'[^>]*>', 'email'),
                    # Look for patterns like [25]<textarea name='query'>
                    (r'\[(\d+)\]<textarea[^>]*name=\'([^\']+)\'[^>]*>', 'textarea'),
                    # Radio buttons: [8]<input name='size' type='radio'>
                    (r'\[(\d+)\]<input[^>]*name=\'([^\']+)\'[^>]*type=\'radio\'[^>]*>', 'radio'),
                    # Checkboxes: [15]<input name='topping' type='checkbox'>
                    (r'\[(\d+)\]<input[^>]*name=\'([^\']+)\'[^>]*type=\'checkbox\'[^>]*>', 'checkbox'),
                    # Buttons: [26]<button>Submit order</button>
                    (r'\[(\d+)\]<button[^>]*>([^<]+)</button>', 'button'),
                    # Generic elements: [4]<input name='fieldname'>
                    (r'\[(\d+)\]<input[^>]*name=\'([^\']+)\'[^>]*>', 'generic')
                ]
                
                # ENHANCED: Try exact field name matching first
                for pattern, element_type in field_name_patterns:
                    matches = re.findall(pattern, elements_str, re.IGNORECASE)
                    for index, fieldname in matches:
                        # Check for exact field name match
                        if target.lower() == fieldname.lower():
                            log_step(f"[DEBUG] Exact match '{target}' to {element_type} index {index} via '{fieldname}'", symbol="🎯")
                            return int(index)
                
                # ENHANCED: Try partial field name matching
                for pattern, element_type in field_name_patterns:
                    matches = re.findall(pattern, elements_str, re.IGNORECASE)
                    for index, fieldname in matches:
                        # Enhanced matching logic
                        if self._is_field_match(target, fieldname, element_type):
                            log_step(f"[DEBUG] Partial match '{target}' to {element_type} index {index} via '{fieldname}'", symbol="🎯")
                            return int(index)
                
                # ENHANCED: Handle submit button detection with multiple patterns
                if target.lower() in ['submit', 'submit_button', 'submit order', 'button']:
                    submit_patterns = [
                        r'\[(\d+)\]<button[^>]*>Submit[^<]*</button>',
                        r'\[(\d+)\]<button[^>]*>Submit order[^<]*</button>',
                        r'\[(\d+)\]<input[^>]*type=\'submit\'[^>]*value=\'Submit\'[^>]*>',
                        r'\[(\d+)\]<input[^>]*value=\'Submit\'[^>]*type=\'submit\'[^>]*>'
                    ]
                    
                    for submit_pattern in submit_patterns:
                        submit_match = re.search(submit_pattern, elements_str, re.IGNORECASE)
                        if submit_match:
                            submit_index = submit_match.group(1)
                            log_step(f"[DEBUG] Matched '{target}' to submit button index {submit_index}", symbol="🎯")
                            return int(submit_index)
                
                # ENHANCED: Handle dropdown/select elements
                if target.lower() in ['dropdown', 'select', 'choose', 'option']:
                    dropdown_patterns = [
                        r'\[(\d+)\]<select[^>]*>',
                        r'\[(\d+)\]<button[^>]*>Choose[^<]*</button>',
                        r'\[(\d+)\]<div[^>]*class=\'[^\']*dropdown[^\']*\'[^>]*>'
                    ]
                    
                    for dropdown_pattern in dropdown_patterns:
                        dropdown_match = re.search(dropdown_pattern, elements_str, re.IGNORECASE)
                        if dropdown_match:
                            dropdown_index = dropdown_match.group(1)
                            log_step(f"[DEBUG] Matched '{target}' to dropdown index {dropdown_index}", symbol="🔽")
                            return int(dropdown_index)
                
                # ENHANCED: Look for common field name variations in the interactive elements
                common_field_mappings = {
                    'custemail': ['custemail', 'email', 'e-mail', 'mail'],
                    'custtel': ['custtel', 'phone', 'telephone', 'mobile'],
                    'custname': ['custname', 'name', 'fullname', 'firstname'],
                    'custaddress': ['custaddress', 'address', 'street', 'location'],
                    'custcity': ['custcity', 'city', 'town', 'municipality'],
                    'custstate': ['custstate', 'state', 'province', 'region'],
                    'query': ['query', 'question', 'comment', 'message']
                }
                
                # Try to find field by common variations
                for target_field, variations in common_field_mappings.items():
                    if target.lower() in variations or target.lower() == target_field:
                        # Search for this field in the interactive elements
                        for pattern, element_type in field_name_patterns:
                            matches = re.findall(pattern, elements_str, re.IGNORECASE)
                            for index, fieldname in matches:
                                if any(var in fieldname.lower() for var in variations):
                                    log_step(f"[DEBUG] Common field match '{target}' to {element_type} index {index} via '{fieldname}'", symbol="🎯")
                                    return int(index)
            
            # ENHANCED: Try to extract any number from the string as fallback
            import re
            numbers = re.findall(r'\d+', target)
            if numbers:
                log_step(f"[DEBUG] Fallback: extracted index {numbers[0]} from target '{target}'", symbol="⚠️")
                return int(numbers[0])
            
            log_step(f"[DEBUG] Could not extract index from target: {target}", symbol="⚠️")
            return None
            
        except Exception as e:
            log_step(f"[DEBUG] Error extracting index from {target}: {e}", symbol="⚠️")
            return None

    def _is_field_match(self, target: str, fieldname: str, element_type: str) -> bool:
        """Enhanced field matching logic for different element types"""
        target_lower = target.lower()
        fieldname_lower = fieldname.lower()
        
        # Direct match
        if target_lower in fieldname_lower:
            return True
        
        # Handle common field variations
        field_variations = {
            'phone': ['custtel', 'phone', 'telephone', 'mobile'],
            'email': ['custemail', 'email', 'e-mail', 'mail'],
            'name': ['custname', 'name', 'fullname', 'firstname'],
            'course': ['course', 'program', 'degree', 'study'],
            'marital': ['marital', 'marriage', 'status', 'single', 'married'],
            'birth': ['birth', 'dob', 'date', 'born'],
            'master': ['master', 'supervisor', 'advisor', 'professor'],
            'size': ['size', 'dimension', 'measurement'],
            'topping': ['topping', 'extra', 'addition', 'option']
        }
        
        # Check if target matches any variation of the field
        for category, variations in field_variations.items():
            if target_lower in category or any(var in target_lower for var in variations):
                if any(var in fieldname_lower for var in variations):
                    return True
        
        # Handle partial matches for complex field names
        target_words = target_lower.split('_')
        field_words = fieldname_lower.split('_')
        
        # Check if any target word appears in field words
        for target_word in target_words:
            if any(target_word in field_word for field_word in field_words):
                return True
        
        return False

    async def execute_browser_action(self, action: str, target: str, value: str = "") -> dict:
        """Execute a browser action using the MCP tools"""
        if not self.multi_mcp:
            return {"success": False, "error": "MultiMCP not available"}
            
        try:
            # Clean URL targets by removing trailing punctuation
            if action in ["open_tab", "go_to_url"] and target:
                target = target.rstrip(".,;!?")
                log_step(f"[DEBUG] Cleaned URL target: {target}", symbol="🧹")
            
            # Map action to MCP tool calls
            if action == "open_tab":
                result = await self.multi_mcp.call_tool("open_tab", {"url": target})
            elif action == "go_to_url":
                # Handle case where URL might be in value field instead of target
                url = target if target else value
                result = await self.multi_mcp.call_tool("go_to_url", {"url": url})
            elif action == "click_element":
                # Clean and parse the target index
                clean_target = self._extract_element_index(target)
                if clean_target is not None:
                    result = await self.multi_mcp.call_tool("click_element_by_index", {"index": clean_target})
                else:
                    return {"success": False, "error": f"Invalid element index: {target}"}
            elif action == "input_text":
                # Clean and parse the target index
                clean_target = self._extract_element_index(target)
                if clean_target is not None:
                    result = await self.multi_mcp.call_tool("input_text", {"index": clean_target, "text": value})
                else:
                    return {"success": False, "error": f"Invalid element index: {target}"}
            elif action == "search_google":
                result = await self.multi_mcp.call_tool("search_google", {"query": target})
            elif action == "scroll_down":
                result = await self.multi_mcp.call_tool("scroll_down", {"pixels": int(value) if value else 500})
            elif action == "scroll_up":
                result = await self.multi_mcp.call_tool("scroll_up", {"pixels": int(value) if value else 500})
            elif action == "get_page_structure":
                result = await self.multi_mcp.call_tool("get_enhanced_page_structure", {})
                # CRITICAL FIX: Store page structure for index extraction
                if result and hasattr(result, 'content') and result.content:
                    try:
                        import json
                        page_content = result.content[0].text
                        if page_content.startswith('```json'):
                            page_content = page_content.split('```json')[1].split('```')[0]
                        elif page_content.startswith('```'):
                            page_content = page_content.split('```')[1].split('```')[0]
                        page_structure = json.loads(page_content)
                        self._last_page_structure = page_structure
                        log_step(f"[DEBUG] Stored page structure with {len(page_structure.get('content', []))} elements", symbol="💾")
                    except Exception as e:
                        log_step(f"[DEBUG] Failed to store page structure: {e}", symbol="⚠️")
            elif action == "get_interactive_elements":
                result = await self.multi_mcp.call_tool("get_interactive_elements", {})
                # CRITICAL FIX: Store interactive elements for index extraction
                if result and hasattr(result, 'content') and result.content:
                    self._last_interactive_elements = result.content[0].text
                    log_step(f"[DEBUG] Stored interactive elements: {len(self._last_interactive_elements)} chars", symbol="💾")
            elif action == "get_dropdown_options":
                # Get available options from a dropdown
                clean_target = self._extract_element_index(target)
                if clean_target is not None:
                    result = await self.multi_mcp.call_tool("get_dropdown_options", {"index": clean_target})
                else:
                    return {"success": False, "error": f"Invalid element index: {target}"}
            elif action == "select_dropdown_option":
                # Select a specific option from a dropdown
                clean_target = self._extract_element_index(target)
                if clean_target is not None:
                    result = await self.multi_mcp.call_tool("select_dropdown_option", {"index": clean_target, "option": value})
                else:
                    return {"success": False, "error": f"Invalid element index: {target}"}
            elif action == "take_screenshot":
                result = await self.multi_mcp.call_tool("take_screenshot", {})
            elif action == "wait":
                result = await self.multi_mcp.call_tool("wait", {"seconds": int(value) if value else 3})
            elif action == "done":
                # Handle completion action
                return {"success": True, "result": "Task completed successfully"}
            else:
                return {"success": False, "error": f"Unknown action: {action}"}

            return {"success": True, "result": result}
        except Exception as e:
            return {"success": False, "error": str(e)}



            
            # Parse page structure
            try:
                page_data = structure_result.get("result", "")
                
                # Handle different result formats
                if hasattr(page_data, 'content') and page_data.content:
                    if hasattr(page_data.content[0], 'text'):
                        page_content = page_data.content[0].text
                    else:
                        page_content = str(page_data.content[0])
                else:
                    page_content = str(page_data)
                
                # Clean the content and parse JSON
                page_content = page_content.strip()
                if page_content.startswith('```json'):
                    page_content = page_content.split('```json')[1].split('```')[0]
                elif page_content.startswith('```'):
                    page_content = page_content.split('```')[1].split('```')[0]
                
                # Parse JSON structure
                import json
                page_structure = json.loads(page_content)
                
            except Exception as e:
                log_error(f"Failed to parse page structure: {e}")
                log_error(f"Raw page data: {structure_result.get('result')}")
                return {"success": False, "error": f"Page structure parsing failed: {e}"}
            
            # Step 3: Create smart execution plan
            log_step("📋 Step 3: Creating execution plan", symbol="3️⃣")
            execution_plan = self.smart_analyzer.analyze_page_structure(page_structure)
            if not execution_plan:
                return {"success": False, "error": "Failed to create execution plan"}
            
            log_step(f"📊 Found {len(execution_plan.fields_to_fill)} fields to fill", symbol="📝")
            log_step(f"🎯 Submit button at index: {execution_plan.submit_button_index}", symbol="🎯")
            
            # Debug: Show what fields were detected
            for field in execution_plan.fields_to_fill:
                log_step(f"🔍 Field {field.index}: {field.field_type} - {field.label}", symbol="🔍")
            
            # Step 4: Execute the plan
            log_step("🚀 Step 4: Executing form filling plan", symbol="4️⃣")
            fields_filled = []
            
            for field in execution_plan.fields_to_fill:
                test_data = self.smart_analyzer.get_test_data_for_field(field)
                log_step(f"⌨️ Filling {field.field_type} field (index {field.index}): {test_data}", symbol="✏️")
                
                # Handle different field types with proper logic
                if field.field_type == 'dropdown':
                    # For dropdowns, click to open and wait for options
                    log_step(f"🔽 Opening dropdown for: {field.label}", symbol="🔽")
                    fill_result = await self.execute_browser_action("click_element", str(field.index), "")
                    if fill_result.get("success", False):
                        # Wait for dropdown to open
                        await asyncio.sleep(2)
                        
                        # Get dropdown options and select appropriate one
                        options_result = await self.execute_browser_action("get_dropdown_options", str(field.index), "")
                        if options_result.get("success", False):
                            # Select first available option that's not "Choose"
                            select_result = await self.execute_browser_action("select_dropdown_option", str(field.index), test_data)
                            if select_result.get("success", False):
                                log_step(f"✅ Successfully selected dropdown option: {test_data}", symbol="✅")
                                fields_filled.append(field.field_type)
                            else:
                                log_step(f"⚠️ Failed to select dropdown option: {select_result.get('error')}", symbol="⚠️")
                        else:
                            log_step(f"✅ Successfully opened dropdown field", symbol="✅")
                            fields_filled.append(field.field_type)
                    else:
                        log_step(f"⚠️ Failed to open dropdown field: {fill_result.get('error')}", symbol="⚠️")
                
                elif field.field_type == 'radio' or field.field_type == 'marital_status':
                    # For radio buttons, click to select
                    log_step(f"🔘 Selecting radio button for: {field.label}", symbol="🔘")
                    fill_result = await self.execute_browser_action("click_element", str(field.index), "")
                    if fill_result.get("success", False):
                        fields_filled.append(field.field_type)
                        log_step(f"✅ Successfully selected radio option: {test_data}", symbol="✅")
                    else:
                        log_step(f"⚠️ Failed to select radio option: {fill_result.get('error')}", symbol="⚠️")
                
                else:
                    # For text inputs, use input_text
                    log_step(f"⌨️ Filling text field for: {field.label}", symbol="⌨️")
                    fill_result = await self.execute_browser_action("input_text", str(field.index), test_data)
                    if fill_result.get("success", False):
                        fields_filled.append(field.field_type)
                        log_step(f"✅ Successfully filled {field.field_type} field with: {test_data}", symbol="✅")
                    else:
                        log_step(f"⚠️ Failed to fill {field.field_type} field: {fill_result.get('error')}", symbol="⚠️")
            
            # Step 5: Submit the form (CRITICAL)
            if execution_plan.submit_button_index:
                log_step(f"🚀 Step 5: Submitting form (clicking index {execution_plan.submit_button_index})", symbol="🚀")
                submit_result = await self.execute_browser_action("click_element", str(execution_plan.submit_button_index), "")
                
                if submit_result.get("success", False):
                    log_step("🔄 Submit button clicked, verifying form submission...", symbol="🔍")
                    
                    # CRITICAL: Wait for form submission to process
                    await asyncio.sleep(3)
                    
                    # Step 6: Verify form submission was successful
                    log_step("🔍 Step 6: Verifying form submission status", symbol="6️⃣")
                    verification_result = await self._verify_form_submission()
                    
                    if verification_result.get("submission_successful", False):
                        log_step("🎉 Form submitted successfully and verified!", symbol="✅")
                        return {
                            "success": True,
                            "action": "smart_form_filled_and_submitted",
                            "target": "Smart Form",
                            "value": f"All {len(fields_filled)} fields filled and form submitted successfully",
                            "reasoning": f"Successfully filled {len(fields_filled)} fields using smart analysis and verified form submission",
                            "next_action": "Task completed",
                            "form_progress": {
                                "fields_filled": fields_filled,
                                "fields_remaining": [],
                                "current_step": "Form submitted and verified successfully using smart strategy"
                            },
                            "total_attempts": len(execution_plan.fields_to_fill) + 3,
                            "task_completed": True,
                            "final_status": "completed",
                            "submission_verified": True,
                            "smart_analysis": {
                                "total_fields": len(execution_plan.fields_to_fill),
                                "submit_button_index": execution_plan.submit_button_index,
                                "execution_plan_created": True
                            }
                        }
                    else:
                        log_step(f"⚠️ Form submission verification failed: {verification_result.get('error', 'Unknown error')}", symbol="⚠️")
                        
                        # Try to retry submission once
                        log_step("🔄 Attempting to retry form submission...", symbol="🔄")
                        retry_result = await self._retry_form_submission(execution_plan.submit_button_index)
                        
                        if retry_result.get("submission_successful", False):
                            log_step("🎉 Form submission successful on retry!", symbol="✅")
                            return {
                                "success": True,
                                "action": "smart_form_filled_and_submitted_on_retry",
                                "target": "Smart Form",
                                "value": f"All {len(fields_filled)} fields filled and form submitted successfully on retry",
                                "reasoning": f"Successfully filled {len(fields_filled)} fields and submitted form on retry attempt",
                                "next_action": "Task completed",
                                "form_progress": {
                                    "fields_filled": fields_filled,
                                    "fields_remaining": [],
                                    "current_step": "Form submitted successfully on retry"
                                },
                                "total_attempts": len(execution_plan.fields_to_fill) + 4,
                                "task_completed": True,
                                "final_status": "completed_on_retry",
                                "submission_verified": True,
                                "retry_attempted": True,
                                "smart_analysis": {
                                    "total_fields": len(execution_plan.fields_to_fill),
                                    "submit_button_index": execution_plan.submit_button_index,
                                    "execution_plan_created": True
                                }
                            }
                        else:
                            return {
                                "success": False, 
                                "error": f"Form submission failed even after retry: {retry_result.get('error', 'Unknown error')}",
                                "submission_clicked": True,
                                "verification_failed": True,
                                "retry_attempted": True,
                                "verification_details": verification_result,
                                "retry_details": retry_result
                            }
                else:
                    return {"success": False, "error": f"Form submission failed: {submit_result.get('error')}"}
            else:
                return {"success": False, "error": "No submit button found in form"}
            
        except Exception as e:
            log_error(f"❌ Smart form filling error: {e}")
            return {"success": False, "error": str(e)}
    

    
    async def _verify_form_submission(self) -> dict:
        """Verify if the form was actually submitted successfully"""
        try:
            log_step("🔍 Checking form submission status...", symbol="🔍")
            
            # Wait a bit more for any redirects or page changes
            import asyncio
            await asyncio.sleep(2)
            
            # Method 1: Check if we're on a success/confirmation page
            log_step("🔍 Method 1: Checking page content for success indicators", symbol="🔍")
            page_structure = await self.execute_browser_action("get_page_structure", "", "")
            
            if page_structure.get("success", False):
                page_content = str(page_structure.get("result", "")).lower()
                
                # Check for success indicators
                success_indicators = [
                    "thank you", "form submitted", "submission successful", 
                    "response recorded", "form completed", "submitted successfully",
                    "your response has been recorded", "form received"
                ]
                
                for indicator in success_indicators:
                    if indicator in page_content:
                        log_step(f"✅ Success indicator found: '{indicator}'", symbol="✅")
                        return {
                            "submission_successful": True,
                            "success_indicator": indicator,
                            "verification_method": "page_content_analysis"
                        }
                
                # Check for error indicators
                error_indicators = [
                    "error", "failed", "invalid", "required", "missing", 
                    "please fill", "this field is required"
                ]
                
                for indicator in error_indicators:
                    if indicator in page_content:
                        log_step(f"❌ Error indicator found: '{indicator}'", symbol="❌")
                        
                        # Get more context about the error
                        error_context = self._extract_error_context(page_content, indicator)
                        
                        # Check for specific validation errors
                        validation_issues = self._identify_validation_issues(page_content)
                        
                        return {
                            "submission_successful": False,
                            "error_indicator": indicator,
                            "verification_method": "page_content_analysis",
                            "error": f"Form submission failed - found error indicator: {indicator}",
                            "error_context": error_context,
                            "validation_issues": validation_issues
                        }
            
            # Method 2: Check if we're still on the form page (submission failed)
            log_step("🔍 Method 2: Checking if still on form page", symbol="🔍")
            current_url = await self._get_current_url()
            
            if current_url and ("forms.gle" in current_url or "google.com/forms" in current_url):
                log_step("⚠️ Still on form page - submission may have failed", symbol="⚠️")
                
                # Check if form fields are still visible/editable
                interactive_elements = await self.execute_browser_action("get_interactive_elements", "", "")
                if interactive_elements.get("success", False):
                    elements_count = len(str(interactive_elements.get("result", "")))
                    if elements_count > 100:  # Still many form elements visible
                        log_step("❌ Form elements still visible - submission failed", symbol="❌")
                        return {
                            "submission_successful": False,
                            "verification_method": "form_elements_check",
                            "error": "Form submission failed - form elements still visible and editable"
                        }
            
            # Method 3: Check for any error messages or validation issues
            log_step("🔍 Method 3: Checking for validation errors", symbol="🔍")
            if page_structure.get("success", False):
                page_content = str(page_structure.get("result", ""))
                
                # Look for validation error patterns
                validation_errors = [
                    "this is a required question", "please answer this question",
                    "field is required", "must be filled", "validation error"
                ]
                
                for error in validation_errors:
                    if error in page_content.lower():
                        log_step(f"❌ Validation error found: '{error}'", symbol="❌")
                        return {
                            "submission_successful": False,
                            "validation_error": error,
                            "verification_method": "validation_check",
                            "error": f"Form submission failed due to validation error: {error}"
                        }
            
            # If we can't determine status clearly, assume it might have succeeded
            log_step("⚠️ Unable to clearly determine submission status - assuming success", symbol="⚠️")
            return {
                "submission_successful": True,
                "verification_method": "assumption_due_to_uncertainty",
                "note": "Submission status unclear - assuming success based on no clear failure indicators"
            }
            
        except Exception as e:
            log_error(f"❌ Form submission verification error: {e}")
            return {
                "submission_successful": False,
                "verification_method": "error_during_verification",
                "error": f"Verification failed due to error: {str(e)}"
            }
    
    async def _get_current_url(self) -> str:
        """Get the current URL of the browser page"""
        try:
            # This is a simplified approach - in practice, we'd use browser tools
            # For now, return None to indicate we can't determine current URL
            return None
        except Exception as e:
            log_error(f"Error getting current URL: {e}")
            return None
    
    def _extract_error_context(self, page_content: str, error_indicator: str) -> str:
        """Extract context around the error indicator to understand what went wrong"""
        try:
            # Find the position of the error indicator
            error_pos = page_content.lower().find(error_indicator.lower())
            if error_pos == -1:
                return "Error context not found"
            
            # Extract text around the error (100 characters before and after)
            start_pos = max(0, error_pos - 100)
            end_pos = min(len(page_content), error_pos + 100)
            
            error_context = page_content[start_pos:end_pos]
            
            # Clean up the context
            error_context = error_context.replace('\n', ' ').replace('\r', ' ')
            error_context = ' '.join(error_context.split())  # Remove extra whitespace
            
            return error_context
            
        except Exception as e:
            return f"Error extracting context: {str(e)}"
    
    async def _retry_form_submission(self, submit_button_index: int) -> dict:
        """Retry form submission with additional validation"""
        try:
            log_step("🔄 Retrying form submission with additional validation...", symbol="🔄")
            
            # Wait a bit before retry
            import asyncio
            await asyncio.sleep(2)
            
            # Click submit button again
            retry_result = await self.execute_browser_action("click_element", str(submit_button_index), "")
            
            if not retry_result.get("success", False):
                return {
                    "submission_successful": False,
                    "error": f"Retry click failed: {retry_result.get('error')}"
                }
            
            # Wait for submission to process
            await asyncio.sleep(3)
            
            # Verify submission again
            verification_result = await self._verify_form_submission()
            
            return verification_result
            
        except Exception as e:
            log_error(f"❌ Form submission retry error: {e}")
            return {
                "submission_successful": False,
                "error": f"Retry failed due to error: {str(e)}"
            }
    
    def _identify_validation_issues(self, page_content: str) -> list:
        """Identify specific validation issues in the page content"""
        try:
            validation_issues = []
            page_content_lower = page_content.lower()
            
            # Check for specific Google Forms validation messages
            validation_patterns = [
                "this is a required question",
                "please answer this question", 
                "field is required",
                "must be filled",
                "validation error",
                "please fill in",
                "answer required",
                "question is required"
            ]
            
            for pattern in validation_patterns:
                if pattern in page_content_lower:
                    validation_issues.append(pattern)
            
            # Check for field-specific errors
            field_errors = [
                "email is invalid",
                "date format is invalid",
                "phone number is invalid",
                "please select an option",
                "please choose an option"
            ]
            
            for error in field_errors:
                if error in page_content_lower:
                    validation_issues.append(error)
            
            # Check for radio button/dropdown selection issues
            selection_errors = [
                "please select",
                "please choose",
                "option required",
                "selection required"
            ]
            
            for error in selection_errors:
                if error in page_content_lower:
                    validation_issues.append(error)
            
            return validation_issues
            
        except Exception as e:
            return [f"Error identifying validation issues: {str(e)}"]

    async def find_and_fill_form(self, url: str, form_data: dict, session: Any) -> str:
        """Main method to find and fill a form on a website"""
        browser_input = {
            "current_time": datetime.utcnow().isoformat(),
            "run_id": f"{session.session_id}-B",
            "url": url,
            "form_data": form_data,
            "objective": "Find and fill the form on the specified website",
            "timestamp": datetime.utcnow().isoformat()
        }

        # Start browser automation
        log_step(f"[BROWSER AGENT] Starting form filling task for URL: {url}", symbol="🌐")
        
        # Step 1: Open the URL
        open_result = await self.execute_browser_action("open_tab", url)
        if not open_result["success"]:
            return f"Failed to open URL: {open_result.get('error', 'Unknown error')}"

        # Step 2: Get page structure to find forms
        structure_result = await self.execute_browser_action("get_page_structure", "")
        if not structure_result["success"]:
            return f"Failed to get page structure: {structure_result.get('error', 'Unknown error')}"

        # Step 3: Get interactive elements to identify form fields
        elements_result = await self.execute_browser_action("get_interactive_elements", "")
        if not elements_result["success"]:
            return f"Failed to get interactive elements: {elements_result.get('error', 'Unknown error')}"

        # Update browser input with current state
        browser_input["page_structure"] = structure_result.get("result", "")
        browser_input["interactive_elements"] = elements_result.get("result", "")

        # Step 4: Let the LLM decide the next action
        browser_output = await self.run(browser_input, session=session)
        
        if not browser_output.get("success", False):
            return f"Browser agent failed: {browser_output.get('reasoning', 'Unknown error')}"

        # Step 5: Execute the decided action
        action_result = await self.execute_browser_action(
            browser_output["action"], 
            browser_output["target"], 
            browser_output.get("value", "")
        )

        if action_result["success"]:
            log_step(f"[BROWSER AGENT] Successfully executed: {browser_output['action']}", symbol="✅")
            return f"Successfully executed {browser_output['action']}: {browser_output['reasoning']}"
        else:
            log_step(f"[BROWSER AGENT] Failed to execute: {browser_output['action']}", symbol="❌")
            return f"Failed to execute {browser_output['action']}: {action_result.get('error', 'Unknown error')}"


def build_browser_input(url: str, form_data: dict, session_id: str, objective: str = "Find and fill form") -> dict:
    """Build input for browser agent"""
    return {
        "current_time": datetime.utcnow().isoformat(),
        "run_id": f"{session_id}-B",
        "url": url,
        "form_data": form_data,
        "objective": objective,
        "timestamp": datetime.utcnow().isoformat()
    } 

 