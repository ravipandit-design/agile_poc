# Deep-Reasoning Agile Agent POC

A proof-of-concept application that uses AI (Llama 3.1) to analyze requirement documents and generate a deeply nested hierarchy of Epics → User Stories → Subtasks, then syncs them to Jira using the Model Context Protocol (MCP).

## Features

- **AI-Powered Analysis**: Uses Ollama with Llama 3.1:8b to generate Epics, User Stories, and Subtasks
- **File Upload Support**: Upload PDF, DOCX, or TXT files with drag & drop interface
- **Real-time Streaming**: Server-Sent Events (SSE) for live updates as the hierarchy is generated
- **Emergency Stop**: Cancel ongoing generation at any time
- **Interactive Modals**: Click any node to view full details including acceptance criteria, definition of done, and hierarchy context
- **Beautiful UI**: React-based collapsible tree visualization with Tailwind CSS
- **Secure Jira Integration**: Syncs generated artifacts to Jira using MCP with credentials from `.env`
- **Timer**: Tracks analysis duration
- **Nested Structure**: Properly maintains Epic → Story → Subtask relationships

## Architecture

### Backend (FastAPI)
- `/analyze` - SSE endpoint that generates hierarchy in 3 phases
- `/sync-to-jira` - MCP client endpoint that creates Jira issues
- In-memory session cache for storing generated trees

### Frontend (React + Vite)
- Requirement input component
- Real-time tree visualization
- Timer component
- Jira sync control

## Prerequisites

1. **Python 3.9+**
2. **Node.js 18+**
3. **Ollama** installed and running with `llama3.1:8b` model:
   ```bash
   ollama pull llama3.1:8b
   ```
4. **Jira MCP Server** (configured and accessible)

## Installation

### Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Frontend Setup

```bash
cd frontend
npm install
```

## Configuration

### Environment Variables

1. Copy the example environment file:
   ```bash
   cd backend
   cp .env.example .env
   ```

2. Edit `.env` and fill in your Jira credentials:
   ```env
   JIRA_BASE_URL="https://your-domain.atlassian.net"
   JIRA_USER_EMAIL="your-email@example.com"
   JIRA_API_TOKEN="your-api-token"
   ```

3. **Security Note**: Never commit `.env` to version control. It's already in `.gitignore`.

### MCP Server Configuration

The MCP server will receive Jira credentials via environment variables automatically. You can optionally configure the MCP server command in `.env`:

```env
JIRA_MCP_COMMAND="npx"
JIRA_MCP_ARGS=["-y", "@modelcontextprotocol/server-jira"]
```

### Jira Custom Fields

The code uses standard Jira custom fields:
- `customfield_10011` - Epic Name
- `customfield_10014` - Epic Link

Adjust these in `backend/main.py` if your Jira instance uses different field IDs.

## Running the Application

### 1. Start Ollama (if not running)

```bash
ollama serve
```

### 2. Start Backend

```bash
cd backend
source venv/bin/activate
python main.py
```

Or with uvicorn:
```bash
uvicorn main:app --reload --port 8000
```

### 3. Start Frontend

```bash
cd frontend
npm run dev
```

The application will be available at `http://localhost:5173`

## Usage

1. **Analyze Requirements**:
   - Upload a requirement document (PDF, DOCX, or TXT) using drag & drop or file browser
   - Click "Analyze Requirements"
   - Watch the hierarchy build in real-time as Epics, Stories, and Subtasks are generated
   - Use the "STOP GENERATION" button to cancel analysis if needed
   - Timer tracks the analysis duration

2. **View Details**:
   - Click on any Epic, Story, or Subtask node to view full details in a modal
   - Modal shows description, acceptance criteria, definition of done, and hierarchy context

3. **Sync to Jira**:
   - Wait for analysis to complete
   - Enter your Jira Project Key (e.g., "MYPROJ")
   - Click "Sync to Jira"
   - The tree will update with Jira issue keys

## Project Structure

```
.
├── backend/
│   ├── main.py                 # FastAPI application
│   ├── mcp_client_utils.py     # MCP client utilities
│   └── requirements.txt        # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── RequirementInput.jsx
│   │   │   ├── ResultsTree.jsx
│   │   │   ├── SyncControl.jsx
│   │   │   └── Timer.jsx
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## System Prompts

The application uses carefully crafted system prompts for each phase:

- **Epics**: Focus on quarterly goals with Reporting and Storytelling value
- **User Stories**: Include Definition of Done, User Personas, and Acceptance Criteria
- **Subtasks**: Technical implementation details

## Troubleshooting

### Ollama Connection Issues
- Ensure Ollama is running: `ollama list`
- Verify model is installed: `ollama pull llama3.1:8b`

### MCP Connection Issues
- Check that your Jira MCP server is properly configured
- Verify the MCP server command and arguments in `mcp_client_utils.py`
- Check MCP server logs for connection errors

### CORS Issues
- Ensure backend CORS settings include your frontend URL
- Default: `http://localhost:5173`

## Development Notes

- The backend uses in-memory caching (sessions are lost on restart)
- For production, consider using Redis or a database for session storage
- MCP tool names may vary based on your Jira MCP server implementation
- Adjust Jira custom field IDs based on your instance configuration

## License

This is a proof-of-concept project for demonstration purposes.

