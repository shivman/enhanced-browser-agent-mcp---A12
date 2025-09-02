# S12 Project Overview: Agentic AI System

## 🎯 Project Purpose

This is an **Agentic AI System** (Session 12) that implements a sophisticated multi-agent architecture for solving complex tasks through reasoning, tool usage, and memory. The system can handle various types of queries including web automation, document processing, mathematical calculations, and more.

## 🏗️ System Architecture

### Core Components

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           S12 AGENTIC SYSTEM                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐          │
│  │   PERCEPTION    │    │    DECISION     │    │   SUMMARIZER    │          │
│  │                 │    │                 │    │                 │          │
│  │ • Route Logic   │    │ • Plan Creation │    │ • Final Summary │          │
│  │ • Entity Extract│    │ • Tool Selection│    │ • Result Format │          │
│  │ • Goal Analysis │    │ • Code Gen      │    │ • User Output   │          │
│  └─────────────────┘    └─────────────────┘    └─────────────────┘          │
│           │                       │                       │                 │
│           ▼                       ▼                       ▼                 │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                    ROUTE SELECTION                                  │    │
│  │                                                                     │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │    │
│  │  │  SUMMARIZE  │  │   DECISION  │  │   BROWSER   │  │   CUSTOM    │ │    │
│  │  │             │  │             │  │             │  │             │ │    │
│  │  │ • LLM Only  │  │ • Tool Use  │  │ • Web Auto  │  │ • Extensible│ │    │
│  │  │ • No Tools  │  │ • Code Gen  │  │ • Form Fill │  │ • New Types │ │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘ │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                    │                                        │
│                                    ▼                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                    MCP SERVERS                                      │    │
│  │                                                                     │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │    │
│  │  │  DOCUMENTS  │  │ WEBBROWSING │  │    MATH     │  │   MEMORY    │ │    │
│  │  │             │  │             │  │             │  │             │ │    │
│  │  │ • PDF/Text  │  │ • Browser   │  │ • Calc      │  │ • History   │ │    │
│  │  │ • Web Pages │  │ • Forms     │  │ • Python    │  │ • Sessions  │ │    │
│  │  │ • Extraction│  │ • Automation│  │ • Shell     │  │ • Search    │ │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘ │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 📁 Directory Structure

### Core Agent Modules
- **`agent/`** - Core agent infrastructure
  - `agent_loop3.py` - Main agent execution loop
  - `agentSession.py` - Session management and snapshots
  - `contextManager.py` - Context and graph management
  - `model_manager.py` - LLM integration (Gemini/Ollama)

### Agent Types
- **`perception/`** - Perception agent (route selection)
- **`decision/`** - Decision agent (planning and tool selection)
- **`summarization/`** - Summarizer agent (final output)
- **`browser/`** - BrowserAgent (web automation) ⭐ **NEW**

### MCP Server Integration
- **`mcp_servers/`** - Model Context Protocol servers
  - `multiMCP.py` - Multi-server dispatcher
  - `mcp_server_1.py` - Math tools
  - `mcp_server_2.py` - Document processing
  - `mcp_server_3.py` - Web search
  - `mcp_server_4.py` - Mixed tools

### Browser Automation
- **`browserMCP/`** - Browser automation server
  - `mcp_tools.py` - Browser tool definitions
  - `browser_mcp_stdio.py` - STDIO server
  - `browser_mcp_sse.py` - SSE server

### Supporting Infrastructure
- **`action/`** - Code execution and step management
- **`memory/`** - Memory and session storage
- **`utils/`** - Utility functions and helpers
- **`config/`** - Configuration files
- **`prompts/`** - LLM prompts for each agent

## 🔄 System Flow

### 1. **Initialization**
```python
# main.py
loop = AgentLoop(
    perception_prompt="prompts/perception_prompt.txt",
    decision_prompt="prompts/decision_prompt.txt", 
    summarizer_prompt="prompts/summarizer_prompt.txt",
    browser_prompt="prompts/browser_prompt.txt",  # ⭐ NEW
    multi_mcp=multi_mcp,
    strategy="exploratory"
)
```

### 2. **Perception Phase**
- Analyzes user query
- Identifies entities and requirements
- Determines routing strategy:
  - `route = "summarize"` - Direct summarization
  - `route = "decision"` - Tool-based planning
  - `route = "browser"` - Web automation ⭐ **NEW**

### 3. **Agent Execution**
- **Summarizer**: Direct LLM processing
- **Decision**: Tool selection and code generation
- **BrowserAgent**: Web automation and form filling ⭐ **NEW**

### 4. **MCP Server Integration**
- **Documents**: PDF/text processing, web extraction
- **Webbrowsing**: Browser automation via browserMCP
- **Math**: Calculations, Python execution
- **Memory**: Session history and search

## 🛠️ Key Technologies

### LLM Integration
- **Gemini 2.0 Flash** (default)
- **Ollama** (local models: phi4, gemma3, qwen2.5)
- **Model Manager** - Unified interface

### MCP (Model Context Protocol)
- **STDIO Transport** - Local server communication
- **SSE Transport** - Browser automation
- **MultiMCP** - Server aggregation

### Browser Automation
- **Playwright** - Web browser control
- **BrowserMCP** - MCP-compatible browser server
- **Form Detection** - Intelligent form filling

### Memory System
- **FAISS** - Vector similarity search
- **Session Logs** - Persistent storage
- **Memory Indexer** - Automatic indexing

## 🎯 Agent Types

### 1. **Perception Agent**
- **Purpose**: Route selection and goal analysis
- **Input**: User query, memory, context
- **Output**: Routing decision + instruction
- **Key Features**:
  - Entity extraction
  - Goal achievement assessment
  - Route determination (summarize/decision/browser)

### 2. **Decision Agent**
- **Purpose**: Tool selection and code generation
- **Input**: Perception output, available tools
- **Output**: Execution plan with code variants
- **Key Features**:
  - Tool description integration
  - Multi-variant code generation
  - Plan graph construction

### 3. **Summarizer Agent**
- **Purpose**: Final result synthesis
- **Input**: All execution results and context
- **Output**: User-friendly summary
- **Key Features**:
  - Context-aware summarization
  - Format specification
  - Error handling

### 4. **BrowserAgent** ⭐ **NEW**
- **Purpose**: Web automation and form filling
- **Input**: URL and form data
- **Output**: Form completion status
- **Key Features**:
  - Multi-step form filling
  - Intelligent element identification
  - Error recovery and retry logic
  - Cognitive browser automation

## 🔧 Configuration

### Model Configuration (`config/models.json`)
```json
{
  "defaults": {
    "text_generation": "gemini",
    "embedding": "nomic"
  },
  "models": {
    "gemini": {
      "type": "gemini",
      "model": "gemini-2.0-flash"
    }
  }
}
```

### MCP Server Configuration (`config/mcp_server_config.yaml`)
```yaml
mcp_servers:
  - id: documents
    script: mcp_server_2.py
    description: "Document processing"
  - id: webbrowsing
    script: http://localhost:8100/sse
    transport: sse
    description: "Browser automation"
```

### Agent Profiles (`config/profiles.yaml`)
```yaml
agent:
  name: Cortex-R
  strategy:
    planning_mode: exploratory
    max_steps: 3
llm:
  text_generation: gemini
```

## 🚀 Running the System

### Prerequisites
1. **Environment Setup**
   ```bash
   # Install dependencies
   uv sync
   
   # Set environment variables
   export GEMINI_API_KEY="your_api_key"
   ```

2. **BrowserMCP Server** (for web automation)
   ```bash
   # Start browser automation server
   uv run browserMCP/browser_mcp_sse.py
   ```

3. **Main Application**
   ```bash
   # Run the main agent system
   uv run main.py
   ```

### Example Queries
```bash
# Document processing
"What do you know about Don Tapscott and Anthony Williams?"

# Web automation
"Open https://www.inkers.ai in a new tab, and click on Demo Button"

# Mathematical calculation
"Find the ASCII values of characters in INDIA and then return sum of exponentials"

# Form filling
"Navigate to https://example.com/contact and fill the form with my details"
```

## 🧠 Memory System

### Session Management
- **Session Logs**: Persistent storage of all interactions
- **Memory Indexing**: Automatic indexing of completed sessions
- **Memory Search**: Semantic search across historical sessions

### Memory Features
- **Entity Extraction**: Named entity recognition
- **Fuzzy Matching**: Approximate string matching
- **Hybrid Scoring**: Combined semantic and lexical similarity

## 🔄 Execution Modes

### 1. **Conservative Mode**
- Sequential execution
- Limited tool exploration
- Memory fallback enabled

### 2. **Exploratory Mode**
- Parallel execution of variants
- Extensive tool exploration
- Multiple retry strategies

### 3. **Browser Mode** ⭐ **NEW**
- Multi-step form filling
- Intelligent element identification
- Error recovery and retry logic

## 📊 Monitoring and Debugging

### Session Tracking
- **Execution Snapshots**: Record of all tool calls
- **Perception Snapshots**: Route selection history
- **Decision Snapshots**: Planning and code generation
- **Browser Snapshots**: Web automation history ⭐ **NEW**

### Logging
- **Rich Console**: Colorized output with panels
- **Graph Visualization**: Execution plan visualization
- **Error Handling**: Comprehensive error reporting

## 🎯 Assignment 12 Integration

The BrowserAgent represents a **new cognitive mode** that:

1. **Takes 1 instruction** from Perception
2. **Executes N steps internally** until success
3. **Finds and fills forms** on websites
4. **Implements intelligent automation** beyond simple scripting

### Key Features
- **Cognitive Browser Mode**: Not just a wrapper
- **Multi-step Execution**: Can execute N steps internally
- **Form Finding & Filling**: Primary objective
- **Error Recovery**: Fallback strategies
- **Session Tracking**: BrowserSnapshot integration

## 🔮 Future Enhancements

1. **Advanced Form Parsing**: Better URL and form data extraction
2. **Multi-step Workflows**: Complex multi-page form filling
3. **Captcha Handling**: Integration with captcha solving
4. **Form Validation**: Real-time validation feedback
5. **Screenshot Analysis**: Visual element identification

This system represents a sophisticated agentic AI architecture capable of handling complex tasks through intelligent routing, tool usage, and cognitive automation. 

# Find the ASCII values of characters in INDIA and then return sum of exponentials of those values.
# How much Anmol singh paid for his DLF apartment via Capbridge? 
# What do you know about Don Tapscott and Anthony Williams?
# What is the relationship between Gensol and Go-Auto?
# which course are we teaching on Canvas LMS? "H:\DownloadsH\How to use Canvas LMS.pdf"
# Summarize this page: https://theschoolof.ai/
# What is the log value of the amount that Anmol singh paid for his DLF apartment via Capbridge? Hint: use local 
# find the the main difference between latest BMW 7 and 5 series online. Reply back in detail and in markdown.
# How much money did Anmol Singh paid to DLF to buy an apartment in Camelias indirectly? Search local storage agian?
# What are the main differences between Mercedes S Class end E Class. Reply back in markdown list. 
# Who is the current chairman of DLF? Search local documents. 


