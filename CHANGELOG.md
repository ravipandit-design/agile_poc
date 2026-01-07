# Changelog - Professionalization Update

## New Features

### 1. Environment & Jira MCP Configuration
- ✅ Created `.env.example` template file
- ✅ Added `python-dotenv` to requirements (already included)
- ✅ Backend loads environment variables at startup
- ✅ MCP client passes Jira credentials via environment variables
- ✅ Secure credential handling (never logged to console)

### 2. File Upload Support
- ✅ Replaced textarea with drag & drop file upload component
- ✅ Supports PDF, DOCX, and TXT files
- ✅ File validation (type and size limits)
- ✅ Backend `/analyze-file` endpoint with file extraction
- ✅ Text extraction using `pypdf` and `python-docx`
- ✅ Added file processing libraries to requirements.txt

### 3. Emergency Stop Functionality
- ✅ Red "STOP GENERATION" button in FileUpload component
- ✅ Frontend closes SSE connection on stop
- ✅ Backend `/stop` endpoint with cancellation events
- ✅ Global cancellation event per session
- ✅ Cancellation checks before each LLM generation phase
- ✅ Clean cancellation handling with proper cleanup

### 4. Interactive Detail Modals
- ✅ All tree nodes (Epic, Story, Subtask) are clickable
- ✅ DetailModal component with full information display
- ✅ Shows: Description, Acceptance Criteria, Definition of Done, Personas, Technical Details
- ✅ Hierarchy context (Parent/Children information)
- ✅ Jira key display when synced
- ✅ Beautiful modal UI with proper styling

## Technical Changes

### Backend
- `main.py`: 
  - Added `.env` loading with `python-dotenv`
  - New `/analyze-file` endpoint for file uploads
  - New `/stop` endpoint for emergency cancellation
  - Cancellation event system integrated into generation stream
  - File extraction logic moved to `file_extractor.py`
  
- `mcp_client_utils.py`:
  - Loads Jira credentials from `.env`
  - Passes credentials to MCP server via environment variables
  
- `file_extractor.py` (NEW):
  - PDF text extraction using `pypdf`
  - DOCX text extraction using `python-docx`
  - TXT file reading with UTF-8/Latin-1 fallback

### Frontend
- `FileUpload.jsx` (NEW):
  - Drag & drop file upload interface
  - File validation and preview
  - Stop button integration
  - SSE streaming with cancellation handling
  
- `DetailModal.jsx` (NEW):
  - Modal component for node details
  - Full information display
  - Hierarchy context
  - Responsive design
  
- `ResultsTree.jsx`:
  - Made all nodes clickable
  - Integrated DetailModal
  - Parent/children context passing
  
- `App.jsx`:
  - Replaced RequirementInput with FileUpload
  - Added stop handler
  - Updated component integration

### Dependencies
- Added `pypdf==5.1.0` for PDF processing
- Added `python-docx==1.1.2` for Word document processing
- `python-dotenv` already in requirements

## Security Improvements
- ✅ Credentials stored in `.env` (not in code)
- ✅ `.env` in `.gitignore` (never committed)
- ✅ Credentials passed securely to MCP server
- ✅ No credential logging to console

## User Experience Improvements
- ✅ Professional file upload interface
- ✅ Real-time feedback during analysis
- ✅ Ability to cancel long-running operations
- ✅ Rich detail views for all artifacts
- ✅ Clear hierarchy context in modals

