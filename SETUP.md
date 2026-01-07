# Quick Setup Guide

## Prerequisites Check

1. **Python 3.9+**: `python --version`
2. **Node.js 18+**: `node --version`
3. **Ollama**: Install from https://ollama.ai
4. **Ollama Model**: Run `ollama pull llama3.1:8b`

## Step-by-Step Setup

### 1. Backend Setup

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows:
# venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Start Ollama (if not already running)
ollama serve

# In a new terminal, start the backend
python main.py
# Or: uvicorn main:app --reload --port 8000
```

### 2. Frontend Setup

```bash
# Navigate to frontend directory (in a new terminal)
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

### 3. Access the Application

Open your browser to: `http://localhost:5173`

## Testing the Application

1. **Test Analysis**:
   - Paste some requirement text in the input area
   - Click "Analyze Requirements"
   - Watch the tree build in real-time

2. **Test Jira Sync** (requires MCP server):
   - Complete an analysis first
   - Enter a Jira Project Key
   - Click "Sync to Jira"
   - Tree should update with Jira issue keys

## Troubleshooting

### Backend won't start
- Check if port 8000 is available
- Verify Ollama is running: `ollama list`
- Check Python version: `python --version`

### Frontend won't start
- Check if port 5173 is available
- Verify Node.js version: `node --version`
- Try deleting `node_modules` and running `npm install` again

### Analysis fails
- Ensure Ollama is running: `ollama serve`
- Verify model is installed: `ollama list | grep llama3.1`
- Check backend logs for errors

### Jira sync fails
- Verify MCP server is configured in `backend/mcp_client_utils.py`
- Check MCP server is accessible
- Review backend logs for MCP connection errors

