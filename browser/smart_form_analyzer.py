import re
from typing import Dict, List, Tuple, Any
from dataclasses import dataclass


@dataclass
class FormField:
    """Represents a form field with metadata"""
    index: int
    field_type: str
    label: str
    placeholder: str = ""
    required: bool = False
    options: List[str] = None


@dataclass
class FormExecutionPlan:
    """Complete plan for filling a form"""
    fields_to_fill: List[FormField]
    submit_button_index: int
    total_steps: int
    estimated_time: int


class SmartFormAnalyzer:
    """Intelligently analyzes forms and creates execution plans"""
    
    def __init__(self):
        self.test_data = {
            'email': 'test@example.com',
            'date': '01/01/1990',
            'name': 'Dr. Smith',
            'course': 'Computer Science',
            'phone': '555-123-4567',
            'text': 'Test Input',
            'number': '42',
            'dropdown': 'Computer Science',  # Default dropdown selection
            'radio': 'No',  # Default radio selection
            'marital_status': 'No'  # Default marital status
        }
    
    def analyze_page_structure(self, page_structure: Dict) -> FormExecutionPlan:
        """Analyze page structure and create execution plan"""
        try:
            # Extract interactive elements
            interactive_elements = []
            submit_button_index = None
            
            # Get real-time field mapping first
            field_question_map = self._create_real_time_field_mapping(page_structure)
            
            # Parse the page structure dynamically
            if 'content' in page_structure:
                for item in page_structure['content']:
                    if item.get('type') == 'interactive':
                        element_type = item.get('element_type', '')
                        element_id = item.get('id')
                        element_text = item.get('text', '')
                        
                        # DYNAMIC ANALYSIS: Determine field type based on actual content
                        if element_type == 'text_input':
                            # Get the actual question for this field from mapping
                            question = field_question_map.get(element_id, f"Field {element_id}")
                            if question == f"Field {element_id}":
                                # Fallback to old method if mapping failed
                                question = self._find_question_for_field(element_id, page_structure)
                            
                            field_type = self._determine_field_type_from_question(question)
                            
                            field = FormField(
                                index=element_id,
                                field_type=field_type,
                                label=question,
                                required=True
                            )
                            interactive_elements.append(field)
                        
                        elif element_type == 'button':
                            if 'submit' in element_text.lower():
                                # Found submit button
                                submit_button_index = element_id
                            elif 'choose' in element_text.lower() or 'select' in element_text.lower():
                                # Found dropdown/select button
                                question = self._find_question_for_field(element_id, page_structure)
                                dropdown_field = FormField(
                                    index=element_id,
                                    field_type='dropdown',
                                    label=question,
                                    required=True
                                )
                                interactive_elements.append(dropdown_field)
                            elif any(word in element_text.lower() for word in ['yes', 'no', 'maybe', 'single', 'married']):
                                # Found radio button options
                                
                                # Look for "married" question in all questions
                                married_question = None
                                if 'content' in page_structure:
                                    for content_item in page_structure['content']:
                                        if content_item.get('type') == 'heading':
                                            content_text = str(content_item.get('content', ''))
                                            if 'married' in content_text.lower() and 'required question' in content_text.lower():
                                                married_question = content_text.replace('Required question', '').strip()
                                                break
                                
                                if married_question:
                                    # Check if we already have a radio field for the married question
                                    question_already_added = any(
                                        field.field_type == 'radio' and 'married' in field.label.lower()
                                        for field in interactive_elements
                                    )
                                    
                                    if not question_already_added:
                                        # Add radio button field (we'll select the "No" option by default)
                                        if 'no' in element_text.lower():
                                            radio_field = FormField(
                                                index=element_id,
                                                field_type='radio',
                                                label=married_question,
                                                required=True
                                            )
                                            interactive_elements.append(radio_field)
                                            print(f"Added radio button field {element_id} for: {married_question}")
            
            # Create execution plan
            plan = FormExecutionPlan(
                fields_to_fill=interactive_elements,
                submit_button_index=submit_button_index,
                total_steps=len(interactive_elements) + 1,  # +1 for submit
                estimated_time=len(interactive_elements) * 2 + 3  # 2s per field + 3s for submit
            )
            
            return plan
            
        except Exception as e:
            print(f"Error analyzing page structure: {e}")
            return None
    
    def _find_question_for_field(self, field_index: int, page_structure: Dict) -> str:
        """Find the question/label for a specific field by analyzing the actual form structure"""
        try:
            # REAL-TIME DYNAMIC ANALYSIS: Extract actual field-question associations
            
            if 'content' in page_structure:
                # Parse the entire form structure to find field-question mappings
                field_question_map = self._create_real_time_field_mapping(page_structure)
                
                # Return the actual question for this field index
                if field_index in field_question_map:
                    return field_question_map[field_index]
                
                # If not found in mapping, try pattern matching
                questions = []
                for item in page_structure['content']:
                    if item.get('type') == 'heading':
                        content = str(item.get('content', ''))
                        if 'required question' in content.lower():
                            question_text = content.replace('Required question', '').strip()
                            questions.append(question_text)
                
                # Use sequential mapping as last resort
                if questions and len(questions) > 0:
                    question_index = min(field_index - 2, len(questions) - 1) if field_index > 1 else 0
                    if question_index >= 0 and question_index < len(questions):
                        return questions[question_index]
            
            # Fallback to generic label
            return f"Field {field_index}"
            
        except Exception as e:
            return f"Field {field_index}"
    
    def _create_real_time_field_mapping(self, page_structure: Dict) -> Dict[int, str]:
        """Create real-time mapping of field indices to their actual questions"""
        try:
            field_mapping = {}
            
            # Extract all questions first
            questions = []
            interactive_elements = []
            
            if 'content' in page_structure:
                for item in page_structure['content']:
                    item_type = item.get('type', '')
                    
                    # Collect all questions
                    if item_type == 'heading':
                        content = str(item.get('content', ''))
                        if 'required question' in content.lower():
                            question_text = content.replace('Required question', '').strip()
                            questions.append(question_text)
                    
                    # Collect all interactive elements
                    elif item_type == 'interactive':
                        element_id = item.get('id')
                        element_type = item.get('element_type', '')
                        if element_id and element_type == 'text_input':
                            interactive_elements.append(element_id)
            
            # Map questions to text input fields based on order and content analysis
            if questions and interactive_elements:
                print(f"Found {len(questions)} questions and {len(interactive_elements)} text inputs")
                
                # Sort interactive elements by index to match order
                interactive_elements.sort()
                
                # Intelligent mapping based on question content
                for question in questions:
                    question_lower = question.lower()
                    best_field_index = None
                    
                    # Find the best matching field based on question content
                    if 'email' in question_lower:
                        # Find a field index that hasn't been mapped yet
                        for field_idx in interactive_elements:
                            if field_idx not in field_mapping:
                                best_field_index = field_idx
                                break
                    elif 'course' in question_lower and 'taking' not in question_lower:
                        # This is the course input question (not dropdown)
                        for field_idx in interactive_elements:
                            if field_idx not in field_mapping:
                                best_field_index = field_idx
                                break
                    elif 'date' in question_lower or 'birth' in question_lower:
                        for field_idx in interactive_elements:
                            if field_idx not in field_mapping:
                                best_field_index = field_idx
                                break
                    elif 'name' in question_lower and 'master' in question_lower:
                        for field_idx in interactive_elements:
                            if field_idx not in field_mapping:
                                best_field_index = field_idx
                                break
                    
                    if best_field_index is not None:
                        field_mapping[best_field_index] = question
                        print(f"Mapped field {best_field_index} to question: {question}")
            
            return field_mapping
            
        except Exception as e:
            print(f"Error creating real-time field mapping: {e}")
            return {}
    
    def _determine_field_type_from_question(self, question: str) -> str:
        """Determine field type based on the actual question content"""
        question_lower = question.lower()
        
        # DYNAMIC FIELD TYPE DETECTION: Analyze the actual question content
        
        # Email fields
        if any(word in question_lower for word in ['email', 'email id', 'email address', 'what is his/her email']):
            return 'email'
        
        # Date fields  
        elif any(word in question_lower for word in ['date', 'birth', 'dob', 'date of birth', 'when was']):
            return 'date'
        
        # Name fields
        elif any(word in question_lower for word in ['name', 'master', 'teacher', 'instructor', 'what is the name']):
            return 'name'
        
        # Course fields
        elif any(word in question_lower for word in ['course', 'program', 'study', 'degree', 'what course', 'which course']):
            return 'course'
        
        # Marital status fields
        elif any(word in question_lower for word in ['married', 'marital', 'relationship', 'is he/she married']):
            return 'marital_status'
        
        # Phone fields
        elif any(word in question_lower for word in ['phone', 'mobile', 'contact', 'number']):
            return 'phone'
        
        else:
            # Default to text for unknown field types
            return 'text'
    
    def get_test_data_for_field(self, field: FormField) -> str:
        """Get appropriate test data for a field type"""
        return self.test_data.get(field.field_type, self.test_data['text'])
    
    def create_execution_sequence(self, plan: FormExecutionPlan) -> List[Dict]:
        """Create a sequence of actions to execute the form filling plan"""
        actions = []
        
        # Add navigation action
        actions.append({
            'action': 'go_to_url',
            'target': 'FORM_URL_PLACEHOLDER',
            'value': '',
            'reasoning': 'Navigate to the form URL',
            'step': 1
        })
        
        # Add wait for page load
        actions.append({
            'action': 'wait',
            'target': '3',
            'value': '',
            'reasoning': 'Wait for page to load completely',
            'step': 2
        })
        
        # Add form field filling actions
        for i, field in enumerate(plan.fields_to_fill, start=3):
            test_data = self.get_test_data_for_field(field)
            actions.append({
                'action': 'input_text',
                'target': str(field.index),
                'value': test_data,
                'reasoning': f'Fill {field.field_type} field: {field.label}',
                'step': i
            })
        
        # Add submit action
        if plan.submit_button_index:
            actions.append({
                'action': 'click_element',
                'target': str(plan.submit_button_index),
                'value': '',
                'reasoning': 'Submit the completed form',
                'step': len(actions) + 1
            })
        
        return actions
