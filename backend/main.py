"""
FastAPI Backend for Deep-Reasoning Agile Agent
Implements SSE streaming for analysis and MCP client for Jira sync
"""
import json
import uuid
import asyncio
import os
import logging
import base64
from typing import Dict, Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sse_starlette.sse import EventSourceResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from starlette.requests import Request as StarletteRequest
import httpx

import ollama
try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp_client_utils import create_mcp_session, get_jira_tools
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False
    print("Warning: MCP libraries not available. Jira sync will not work.")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()
logger.info("Environment variables loaded from .env file")

app = FastAPI(title="Deep-Reasoning Agile Agent API")
logger.info("FastAPI application initialized")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory cache for generated trees (simplified - only for current session)
session_cache: Dict[str, dict] = {}

# Simplified cancellation: track current active session
current_active_session: Optional[str] = None
cancellation_events: Dict[str, asyncio.Event] = {}

# Ollama model name
OLLAMA_MODEL = "llama3.1:8b"

# Jira configuration from .env
JIRA_BASE_URL = os.getenv("JIRA_BASE_URL", "")
JIRA_USER_EMAIL = os.getenv("JIRA_USER_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")

# Import file extractor
from file_extractor import extract_text_from_file


class SyncRequest(BaseModel):
    session_id: Optional[str] = None
    project_key: str
    full_tree_data: Optional[dict] = None  # Stateless: accept full tree data


class AnalyzeRequest(BaseModel):
    requirement_text: str


class StopRequest(BaseModel):
    session_id: str


def create_system_prompt(phase: str) -> str:
    """Create system prompts for different phases"""
    if phase == "epics":
        return """You are an Agile Product Manager. Generate only any 2 distinct Epics based on the requirement document.
Each Epic should focus on quarterly goals and must include "Reporting" and "Storytelling" value. Ensure the description of Epics are very detailed and specific.
Return ONLY a JSON array of Epics. Each Epic must have:
- title: string
- description: string
- focus_area: string (must include Reporting or Storytelling)

Format: [{"title": "...", "description": "...", "focus_area": "..."}, ...]
Return ONLY the JSON array, no markdown, no explanations."""
    
    elif phase == "stories":
        return """You are an Agile Product Manager. Generate only any 2 distinct User Stories for the given Epic. Ensure the description and acceptance criteria of User Stories are very detailed and specific to granular level and are specific to the epic in hand.
Each User Story MUST include:
- title: string
- description: string
- definition_of_done: string
- user_personas: string (format: "As a [role], I want [goal] so that [benefit]")
- acceptance_criteria: array of strings

Return ONLY a JSON array of User Stories.
Format: [{"title": "...", "description": "...", "definition_of_done": "...", "user_personas": "...", "acceptance_criteria": [...]}, ...]
Return ONLY the JSON array, no markdown, no explanations."""
    
    elif phase == "subtasks":
        return """You are a Technical Lead. Generate only any 2 distinct Subtasks for the given User Story. Ensure the description and technical details of Subtasks are very detailed to granular level and are specific to the user story in hand.
Each Subtask should be a technical implementation detail.
Include:
- title: string
- description: string
- technical_details: string (e.g., "Schema design", "API endpoint creation", "Unit tests")

Return ONLY a JSON array of Subtasks.
Format: [{"title": "...", "description": "...", "technical_details": "..."}, ...]
Return ONLY the JSON array, no markdown, no explanations."""
    
    return ""


async def generate_with_ollama(
    prompt: str, 
    system_prompt: str, 
    cancellation_event: Optional[asyncio.Event] = None, 
    phase: str = "",
    request: Optional[StarletteRequest] = None
) -> str:
    """Generate response using Ollama with cancellation support"""
    # Cancellation check before API call
    if await check_cancellation(cancellation_event, request):
        logger.info(f"[Cancellation Check] Phase {phase}: Cancelled before API call")
        raise asyncio.CancelledError("Generation cancelled by user")
    else:
        logger.info(f"[Cancellation Check] Phase {phase}: Proceeding with API call")
    
    try:
        # Note: ollama.chat is synchronous/blocking, so we run it in a thread pool
        # This makes it cancellable via asyncio.wait_for or cancellation events
        loop = asyncio.get_event_loop()
        
        # Create a cancellable task wrapper
        # Note: Inside the executor thread, we can only check the cancellation_event
        # The request object is not thread-safe, so we check it before entering the executor
        def run_ollama():
            # Check cancellation event (thread-safe)
            if cancellation_event and cancellation_event.is_set():
                raise asyncio.CancelledError("Generation cancelled before Ollama call")
            
            # This is a blocking call - we can't interrupt it mid-execution
            # but we check before and after
            return ollama.chat(
                model=OLLAMA_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                stream=False
            )
        
        # Run in executor - wrap in wait_for to make it cancellable
        # If cancellation_event is set, we check it before and after
        try:
            # Create a future that can be cancelled
            future = loop.run_in_executor(None, run_ollama)
            
            # Wait for completion, but allow cancellation
            response = await future
            
        except asyncio.CancelledError:
            logger.info(f"Ollama executor task cancelled for Phase {phase}")
            raise
        
        # Cancellation check after API call (before processing response)
        if await check_cancellation(cancellation_event, request):
            logger.info(f"[Cancellation Check] Phase {phase}: Cancelled after API call")
            raise asyncio.CancelledError("Generation cancelled by user")
        
        content = response['message']['content']
        logger.info(f"Received response for Phase {phase}. Length: {len(content)} chars")
        return content
    except asyncio.CancelledError:
        logger.info(f"Ollama call cancelled for Phase {phase}")
        raise
    except Exception as e:
        logger.error(f"Ollama error in Phase {phase}: {e}")
        raise


def parse_json_response(text: str, phase: str = "") -> list:
    """Parse JSON from Ollama response, handling markdown code blocks"""
    text = text.strip()
    # Remove markdown code blocks if present
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()
    
    try:
        parsed = json.loads(text)
        count = len(parsed) if isinstance(parsed, list) else 1
        logger.info(f"Successfully parsed {count} items for Phase {phase}")
        return parsed
    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error in Phase {phase}: {e}")
        logger.error(f"Text preview: {text[:200]}")
        return []


async def check_cancellation(cancellation_event: Optional[asyncio.Event], request: Optional[StarletteRequest] = None) -> bool:
    """Check if the request has been cancelled or disconnected (async)"""
    # Check cancellation event first (most reliable)
    if cancellation_event and cancellation_event.is_set():
        return True
    
    # Check if client disconnected - properly await the coroutine
    if request and hasattr(request, 'is_disconnected'):
        try:
            # request.is_disconnected() is a coroutine and must be awaited
            disconnected = await request.is_disconnected()
            if disconnected:
                logger.info("Client disconnected detected")
                return True
        except (RuntimeError, AttributeError, Exception) as e:
            # Ignore errors - request might not be fully initialized yet
            # This is normal for new requests, so we don't treat it as cancellation
            pass
    
    return False


async def analyze_requirements_stream(requirement_text: str, session_id: str, request: Optional[StarletteRequest] = None):
    """Stream analysis results in 3 phases with cancellation support"""
    global current_active_session
    
    # Set this as the current active session
    current_active_session = session_id
    
    # Create fresh cancellation event for this session
    cancellation_events[session_id] = asyncio.Event()
    cancellation_event = cancellation_events[session_id]
    
    logger.info(f"Starting analysis stream for session: {session_id}")
    
    tree = {
        "session_id": session_id,
        "epics": [],
        "generated_at": datetime.now().isoformat()
    }
    
    try:
        # Small delay to ensure request is fully established before checking disconnection
        await asyncio.sleep(0.05)
        
        # Send session_id in first message
        yield f"data: {json.dumps({'phase': 'start', 'session_id': session_id})}\n\n"
        
        # Check cancellation before Phase 1 (but only after request is established)
        if await check_cancellation(cancellation_event, request):
            logger.info(f"Request cancelled before Phase 1 for session {session_id}")
            yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
            return
        
        # Phase 1: Generate Epics
        epic_prompt = f"""Analyze the following requirement document and generate distinct Epics.
Focus on quarterly goals that include Reporting and Storytelling value.

Requirements:
{requirement_text[:2000]}  # Limit to avoid token issues
"""
        
        yield f"data: {json.dumps({'phase': 'epics', 'status': 'generating'})}\n\n"
        
        if await check_cancellation(cancellation_event, request):
            logger.info(f"Request cancelled during Phase 1 setup for session {session_id}")
            yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
            return
        
        # Use asyncio.wait_for to make the call cancellable
        try:
            epic_response = await asyncio.wait_for(
                generate_with_ollama(
                    epic_prompt,
                    create_system_prompt("epics"),
                    cancellation_event,
                    phase="1: Epics",
                    request=request
                ),
                timeout=None  # No timeout, but allows cancellation
            )
        except asyncio.CancelledError:
            logger.info(f"Phase 1 cancelled during LLM call for session {session_id}")
            yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
            return
        
        epics = parse_json_response(epic_response, phase="1: Epics")
        
        if not epics:
            logger.warning("Epic parsing failed, using fallback epics")
            # Fallback if parsing fails
            epics = [
                {
                    "title": "Reporting & Analytics Epic",
                    "description": "Comprehensive reporting and analytics capabilities",
                    "focus_area": "Reporting"
                },
                {
                    "title": "Storytelling & Communication Epic",
                    "description": "Enhanced storytelling and communication features",
                    "focus_area": "Storytelling"
                }
            ]
        
        # Initialize epics and yield each one immediately as it's created
        for epic_idx, epic in enumerate(epics):
            if await check_cancellation(cancellation_event, request):
                logger.info(f"Request cancelled during epic initialization for session {session_id}")
                yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                return
            epic["jira_key"] = None
            epic["stories"] = []
            tree["epics"].append(epic)
            
            # Yield each epic immediately as it's created
            logger.info(f"Yielding Epic {epic_idx}: {epic['title']}")
            yield f"data: {json.dumps({'type': 'EPIC', 'index': epic_idx, 'data': epic, 'session_id': session_id})}\n\n"
            # Flush buffer to ensure immediate delivery
            await asyncio.sleep(0)
        
        if await check_cancellation(cancellation_event, request):
            logger.info(f"Request cancelled before completing epics for session {session_id}")
            yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
            return
        
        # Phase 2: Generate User Stories for each Epic
        logger.info("Starting Phase 2: User Story Generation")
        for epic_idx, epic in enumerate(epics):
            if await check_cancellation(cancellation_event, request):
                logger.info(f"[Cancellation Check] Phase 2, Epic {epic_idx}: Cancelled")
                yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                return
            
            logger.info(f"Generating stories for Epic {epic_idx}: {epic['title']}")
            yield f"data: {json.dumps({'phase': 'stories', 'epic_index': epic_idx, 'status': 'generating'})}\n\n"
            
            story_prompt = f"""Generate User Stories for this Epic:
Title: {epic['title']}
Description: {epic['description']}
Focus Area: {epic['focus_area']}
"""
            
            try:
                story_response = await asyncio.wait_for(
                    generate_with_ollama(
                        story_prompt,
                        create_system_prompt("stories"),
                        cancellation_event,
                        phase=f"2: Stories (Epic {epic_idx})",
                        request=request
                    ),
                    timeout=None
                )
            except asyncio.CancelledError:
                logger.info(f"Phase 2 cancelled during LLM call for Epic {epic_idx}, session {session_id}")
                yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                return
            
            if await check_cancellation(cancellation_event, request):
                logger.info(f"Request cancelled after story generation for Epic {epic_idx}, session {session_id}")
                yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                return
            
            stories = parse_json_response(story_response, phase=f"2: Stories (Epic {epic_idx})")
            
            if not stories:
                logger.warning(f"Story parsing failed for Epic {epic_idx}, using fallback")
                # Fallback
                stories = [
                    {
                        "title": f"User Story for {epic['title']}",
                        "description": "A user story implementation",
                        "definition_of_done": "All acceptance criteria met, code reviewed, tests passing",
                        "user_personas": f"As a user, I want to use {epic['title']} so that I can achieve my goals",
                        "acceptance_criteria": ["Feature works as expected", "Tests pass"]
                    }
                ]
            
            # Initialize stories and yield each one immediately as it's created
            for story_idx, story in enumerate(stories):
                if await check_cancellation(cancellation_event, request):
                    logger.info(f"Request cancelled during story initialization for session {session_id}")
                    yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                    return
                story["jira_key"] = None
                story["subtasks"] = []
                epic["stories"].append(story)
                
                # Yield each story immediately as it's created
                logger.info(f"Yielding Story {story_idx} for Epic {epic_idx}: {story['title']}")
                yield f"data: {json.dumps({'type': 'STORY', 'epic_index': epic_idx, 'index': story_idx, 'data': story, 'session_id': session_id})}\n\n"
                # Flush buffer to ensure immediate delivery
                await asyncio.sleep(0)
            
            if await check_cancellation(cancellation_event, request):
                logger.info(f"Request cancelled before completing stories for Epic {epic_idx}, session {session_id}")
                yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                return
            
            # Phase 3: Generate Subtasks for each Story
            logger.info("Starting Phase 3: Subtask Generation")
            for story_idx, story in enumerate(stories):
                if await check_cancellation(cancellation_event, request):
                    logger.info(f"[Cancellation Check] Phase 3, Story {story_idx}: Cancelled")
                    yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                    return
                
                logger.info(f"Generating subtasks for Story {story_idx}: {story['title']}")
                yield f"data: {json.dumps({'phase': 'subtasks', 'epic_index': epic_idx, 'story_index': story_idx, 'status': 'generating'})}\n\n"
                
                subtask_prompt = f"""Generate Subtasks for this User Story:
Title: {story['title']}
Description: {story['description']}
Acceptance Criteria: {', '.join(story.get('acceptance_criteria', []))}
"""
                
                try:
                    subtask_response = await asyncio.wait_for(
                        generate_with_ollama(
                            subtask_prompt,
                            create_system_prompt("subtasks"),
                            cancellation_event,
                            phase=f"3: Subtasks (Epic {epic_idx}, Story {story_idx})",
                            request=request
                        ),
                        timeout=None
                    )
                except asyncio.CancelledError:
                    logger.info(f"Phase 3 cancelled during LLM call for Story {story_idx}, session {session_id}")
                    yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                    return
                
                if await check_cancellation(cancellation_event, request):
                    logger.info(f"Request cancelled after subtask generation for Story {story_idx}, session {session_id}")
                    yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                    return
                
                subtasks = parse_json_response(subtask_response, phase=f"3: Subtasks (Epic {epic_idx}, Story {story_idx})")
                
                if not subtasks:
                    logger.warning(f"Subtask parsing failed for Story {story_idx}, using fallback")
                    # Fallback
                    subtasks = [
                        {
                            "title": f"Implement {story['title']}",
                            "description": "Technical implementation",
                            "technical_details": "API endpoint creation, database schema, unit tests"
                        }
                    ]
                
                # Initialize subtasks and yield each one immediately as it's created
                for subtask_idx, subtask in enumerate(subtasks):
                    if await check_cancellation(cancellation_event, request):
                        logger.info(f"Request cancelled during subtask initialization for session {session_id}")
                        yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                        return
                    subtask["jira_key"] = None
                    story["subtasks"].append(subtask)
                    
                    # Yield each subtask immediately as it's created
                    logger.info(f"Yielding Subtask {subtask_idx} for Story {story_idx} (Epic {epic_idx}): {subtask['title']}")
                    yield f"data: {json.dumps({'type': 'SUBTASK', 'epic_index': epic_idx, 'story_index': story_idx, 'index': subtask_idx, 'data': subtask, 'session_id': session_id})}\n\n"
                    # Flush buffer to ensure immediate delivery
                    await asyncio.sleep(0)
                
                if await check_cancellation(cancellation_event, request):
                    logger.info(f"Request cancelled before completing subtasks for Story {story_idx}, session {session_id}")
                    yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
                    return
        
        # Final cancellation check before completion
        if await check_cancellation(cancellation_event, request):
            logger.info(f"Request cancelled before completion for session {session_id}")
            yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
            return
        
        # Store complete tree in cache
        session_cache[session_id] = tree
        logger.info(f"Analysis complete. Session {session_id} cached with {len(tree['epics'])} epics")
        
        # Send final completion message with status
        final_message = f"data: {json.dumps({'status': 'complete', 'phase': 'complete', 'session_id': session_id})}\n\n"
        yield final_message
        # Flush final message
        await asyncio.sleep(0)
        logger.info(f"Final 'complete' message yielded for session {session_id}")
    
    except asyncio.CancelledError:
        logger.info(f"Generation cancelled for session {session_id}")
        try:
            yield f"data: {json.dumps({'phase': 'cancelled', 'session_id': session_id})}\n\n"
            logger.info(f"Cancellation message yielded for session {session_id}")
        except Exception as e:
            logger.error(f"Failed to yield cancellation message: {e}")
    except Exception as e:
        logger.error(f"Error in analysis stream for session {session_id}: {e}", exc_info=True)
        try:
            yield f"data: {json.dumps({'phase': 'error', 'session_id': session_id, 'error': str(e)})}\n\n"
            logger.info(f"Error message yielded for session {session_id}")
        except Exception as send_error:
            logger.error(f"Failed to yield error message: {send_error}")
    finally:
        # Simplified cleanup: just remove from active session tracking
        # global current_active_session
        if current_active_session == session_id:
            current_active_session = None
        # Keep cancellation_events for /stop endpoint, but clear on new request


@app.post("/analyze")
async def analyze_requirements(request: AnalyzeRequest):
    """
    Analyze requirements and generate Epics -> Stories -> Subtasks hierarchy
    Returns SSE stream of generated artifacts
    DEPRECATED: Use /analyze-file instead
    """
    session_id = str(uuid.uuid4())
    cancellation_events[session_id] = asyncio.Event()
    
    return EventSourceResponse(
        analyze_requirements_stream(request.requirement_text, session_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@app.post("/analyze-file")
async def analyze_file(request: Request, file: UploadFile = File(...)):
    """
    Analyze uploaded file (PDF, DOCX, TXT) and generate Epics -> Stories -> Subtasks hierarchy
    Returns SSE stream of generated artifacts
    """
    logger.info(f"File upload received: {file.filename}")
    
    # Validate file type
    allowed_extensions = ['pdf', 'docx', 'txt']
    file_ext = file.filename.lower().split('.')[-1] if '.' in file.filename else ''
    
    if file_ext not in allowed_extensions:
        logger.warning(f"Unsupported file type: {file_ext}")
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}"
        )
    
    # Read file content
    file_content = await file.read()
    file_size = len(file_content)
    logger.info(f"File size: {file_size:,} bytes ({file_size / 1024:.2f} KB)")
    
    # Extract text
    try:
        requirement_text = await extract_text_from_file(file_content, file.filename)
        if not requirement_text or not requirement_text.strip():
            logger.error("Extracted text is empty")
            raise HTTPException(
                status_code=400,
                detail="Could not extract text from file. File may be empty or corrupted."
            )
        logger.info(f"Extracted {len(requirement_text):,} chars from {file.filename}")
    except ValueError as e:
        logger.error(f"Text extraction error: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    
    # Create session and cancellation event
    session_id = str(uuid.uuid4())
    
    # Clear any existing cancellation event for this session (if somehow reused)
    if session_id in cancellation_events:
        cancellation_events[session_id].clear()
    
    # Create fresh cancellation event for this new session
    cancellation_events[session_id] = asyncio.Event()
    logger.info(f"Starting analysis session: {session_id}")
    logger.info("Starting Phase 1: Epic Generation")
    
    # Pass the request object to enable disconnect detection
    # Set proper headers for SSE to prevent buffering
    return EventSourceResponse(
        analyze_requirements_stream(requirement_text, session_id, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # Disable nginx buffering if present
        }
    )


@app.post("/stop")
async def stop_generation(request: StopRequest):
    """
    Emergency stop: Cancel ongoing generation for a session
    Simplified: Uses current_active_session if session_id not provided or not found
    """
    global current_active_session
    
    session_id = request.session_id
    
    # If session_id not found, try to use current active session
    if session_id not in cancellation_events and current_active_session:
        logger.info(f"Session {session_id} not found, using current active session: {current_active_session}")
        session_id = current_active_session
    
    if session_id and session_id in cancellation_events:
        cancellation_events[session_id].set()
        logger.info(f"Cancellation event set for session: {session_id}")
        return {"status": "stopped", "session_id": session_id}
    else:
        logger.warning(f"Stop requested but no active session found (requested: {request.session_id})")
        # Don't raise 404 - just return success to avoid frontend errors
        return {"status": "no_active_session", "message": "No active analysis to stop"}


@app.post("/sync-to-jira")
async def sync_to_jira(request: SyncRequest):
    """
    Sync generated tree to Jira using direct REST API calls
    Stateless: Accepts full_tree_data in request body, falls back to session_cache if needed
    """
    # Stateless approach: Use full_tree_data if provided, otherwise fall back to session_cache
    if request.full_tree_data:
        logger.info("Using full_tree_data from request body (stateless sync)")
        tree = request.full_tree_data
    elif request.session_id and request.session_id in session_cache:
        logger.info(f"Using session_cache for session_id: {request.session_id}")
        tree = session_cache[request.session_id]
    else:
        raise HTTPException(
            status_code=400,
            detail="Either full_tree_data or a valid session_id must be provided"
        )
    
    # Validate project_key
    if not request.project_key or not request.project_key.strip():
        raise HTTPException(
            status_code=400,
            detail="project_key is required and cannot be empty"
        )
    
    # Validate Jira credentials
    jira_base_url = os.getenv("JIRA_BASE_URL")
    jira_user_email = os.getenv("JIRA_USER_EMAIL")
    jira_api_token = os.getenv("JIRA_API_TOKEN")
    
    if not jira_base_url or not jira_user_email or not jira_api_token:
        raise HTTPException(
            status_code=500,
            detail="Jira credentials not configured. Please check JIRA_BASE_URL, JIRA_USER_EMAIL, and JIRA_API_TOKEN in .env file"
        )
    
    project_key = request.project_key.strip().upper()
    logger.info(f"Starting Jira sync for project: {project_key}")
    logger.info(f"Jira Base URL: {jira_base_url}")
    
    # Create Basic Auth header
    auth_string = f"{jira_user_email}:{jira_api_token}"
    auth_bytes = auth_string.encode('ascii')
    auth_b64 = base64.b64encode(auth_bytes).decode('ascii')
    headers = {
        "Authorization": f"Basic {auth_b64}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    created_keys = []
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Helper function to create Jira issue via REST API
            async def create_jira_issue(issue_data: dict, item_type: str, item_title: str) -> str:
                """Create a Jira issue using REST API and return the issue key"""
                url = f"{jira_base_url}/rest/api/3/issue"
                
                logger.info(f"[{item_type}] Creating issue: {item_title}")
                logger.info(f"[{item_type}] Request URL: {url}")
                logger.info(f"[{item_type}] Request body: {json.dumps(issue_data, indent=2)}")
                
                try:
                    response = await client.post(url, headers=headers, json=issue_data)
                    response.raise_for_status()
                    
                    result = response.json()
                    issue_key = result.get("key")
                    
                    if not issue_key:
                        raise ValueError(f"No 'key' field in response: {result}")
                    
                    logger.info(f"[{item_type}] ✓ Created with Jira key: {issue_key}")
                    return issue_key
                    
                except httpx.HTTPStatusError as e:
                    error_detail = "Unknown error"
                    try:
                        error_response = e.response.json()
                        error_detail = error_response.get("errorMessages", [])
                        if not error_detail:
                            error_detail = error_response.get("errors", {})
                    except:
                        error_detail = e.response.text
                    
                    logger.error(f"[{item_type}] HTTP error creating issue '{item_title}': {e.response.status_code} - {error_detail}")
                    raise HTTPException(
                        status_code=500,
                        detail=f"Failed to create {item_type} '{item_title}': {error_detail}"
                    )
                except Exception as e:
                    logger.error(f"[{item_type}] Error creating issue '{item_title}': {e}")
                    raise HTTPException(
                        status_code=500,
                        detail=f"Failed to create {item_type} '{item_title}': {str(e)}"
                    )
            
            # Create Epics
            logger.info(f"Creating {len(tree['epics'])} Epics in project {project_key}")
            for epic_idx, epic in enumerate(tree["epics"]):
                # Jira REST API v3 format for creating Epic
                # Use simple text description for better compatibility
                epic_issue = {
                    "fields": {
                        "project": {"key": project_key},
                        "summary": epic["title"],
                        "description": {
                            "type": "doc",
                            "version": 1,
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [
                                        {
                                            "type": "text",
                                            "text": epic.get("description", "")
                                        }
                                    ]
                                }
                            ]
                        },
                        "issuetype": {"name": "Epic"}
                    }
                }
                
                # Add Epic Name field if customfield_10011 exists (varies by Jira instance)
                # Try to add it, but don't fail if it doesn't work
                try:
                    epic_issue["fields"]["customfield_10011"] = epic["title"]
                except:
                    pass
                
                logger.info(f"[Epic {epic_idx+1}/{len(tree['epics'])}] Creating: \"{epic['title']}\"")
                
                # Create issue via REST API
                epic_key = await create_jira_issue(epic_issue, "Epic", epic["title"])
                
                if not epic_key or not epic_key.startswith(project_key):
                    raise HTTPException(
                        status_code=500,
                        detail=f"Invalid Jira key returned for Epic '{epic['title']}': {epic_key}. Expected key starting with {project_key}"
                    )
                
                epic["jira_key"] = epic_key
                created_keys.append(epic_key)
                
                # Create Stories
                logger.info(f"Creating {len(epic['stories'])} Stories for Epic: {epic['title']} ({epic_key})")
                for story_idx, story in enumerate(epic["stories"]):
                    # Build description as plain text (simpler and more compatible)
                    description_parts = []
                    if story.get("description"):
                        description_parts.append(story.get("description", ""))
                    if story.get("definition_of_done"):
                        description_parts.append(f"\n\n*Definition of Done:*\n{story.get('definition_of_done', '')}")
                    if story.get("user_personas"):
                        description_parts.append(f"\n\n*User Personas:*\n{story.get('user_personas', '')}")
                    if story.get("acceptance_criteria"):
                        ac_list = "\n".join(f"* {ac}" for ac in story.get("acceptance_criteria", []))
                        description_parts.append(f"\n\n*Acceptance Criteria:*\n{ac_list}")
                    
                    description_text = "\n".join(description_parts) if description_parts else ""
                    
                    # Convert to ADF format
                    description_content = []
                    for line in description_text.split("\n"):
                        if line.strip():
                            description_content.append({
                                "type": "paragraph",
                                "content": [{"type": "text", "text": line}]
                            })
                    
                    if not description_content:
                        description_content = [{
                            "type": "paragraph",
                            "content": [{"type": "text", "text": ""}]
                        }]
                    
                    story_issue = {
                        "fields": {
                            "project": {"key": project_key},
                            "summary": story["title"],
                            "description": {
                                "type": "doc",
                                "version": 1,
                                "content": description_content
                            },
                            "issuetype": {"name": "Story"}
                        }
                    }
                    
                    # Add Epic Link field (customfield_10014 - may vary by Jira instance)
                    try:
                        story_issue["fields"]["customfield_10014"] = epic_key
                    except:
                        pass
                    
                    logger.info(f"[Story {story_idx+1}/{len(epic['stories'])}] Creating: \"{story['title']}\" (Epic: {epic_key})")
                    
                    # Create issue via REST API
                    story_key = await create_jira_issue(story_issue, "Story", story["title"])
                    
                    if not story_key or not story_key.startswith(project_key):
                        raise HTTPException(
                            status_code=500,
                            detail=f"Invalid Jira key returned for Story '{story['title']}': {story_key}. Expected key starting with {project_key}"
                        )
                    
                    story["jira_key"] = story_key
                    created_keys.append(story_key)
                    
                    # Create Subtasks
                    logger.info(f"Creating {len(story['subtasks'])} Subtasks for Story: {story['title']} ({story_key})")
                    for subtask_idx, subtask in enumerate(story["subtasks"]):
                        # Build description as plain text
                        description_parts = []
                        if subtask.get("description"):
                            description_parts.append(subtask.get("description", ""))
                        if subtask.get("technical_details"):
                            description_parts.append(f"\n\n*Technical Details:*\n{subtask.get('technical_details', '')}")
                        
                        description_text = "\n".join(description_parts) if description_parts else ""
                        
                        # Convert to ADF format
                        description_content = []
                        for line in description_text.split("\n"):
                            if line.strip():
                                description_content.append({
                                    "type": "paragraph",
                                    "content": [{"type": "text", "text": line}]
                                })
                        
                        if not description_content:
                            description_content = [{
                                "type": "paragraph",
                                "content": [{"type": "text", "text": ""}]
                            }]
                        
                        subtask_issue = {
                            "fields": {
                                "project": {"key": project_key},
                                "summary": subtask["title"],
                                "description": {
                                    "type": "doc",
                                    "version": 1,
                                    "content": description_content
                                },
                                "issuetype": {"name": "Subtask"},
                                "parent": {"key": story_key}  # Link to parent Story
                            }
                        }
                        
                        logger.info(f"[Subtask {subtask_idx+1}/{len(story['subtasks'])}] Creating: \"{subtask['title']}\" (Story: {story_key})")
                        
                        # Create issue via REST API
                        subtask_key = await create_jira_issue(subtask_issue, "Subtask", subtask["title"])
                        
                        if not subtask_key or not subtask_key.startswith(project_key):
                            raise HTTPException(
                                status_code=500,
                                detail=f"Invalid Jira key returned for Subtask '{subtask['title']}': {subtask_key}. Expected key starting with {project_key}"
                            )
                        
                        subtask["jira_key"] = subtask_key
                        created_keys.append(subtask_key)
            
            # Update cache with Jira keys if session_id provided
            if request.session_id:
                session_cache[request.session_id] = tree
            
            # Verify we actually created issues
            if not created_keys:
                raise HTTPException(
                    status_code=500,
                    detail="No issues were created. Check MCP server logs for errors."
                )
            
            logger.info(f"✓ Sync completed successfully. Created {len(created_keys)} issues in project {project_key}")
            logger.info(f"Created Jira keys: {', '.join(created_keys)}")
            
            # Calculate summary
            epic_count = len([k for k in created_keys if any(e.get("jira_key") == k for e in tree["epics"])])
            story_count = len([k for k in created_keys if any(s.get("jira_key") == k for e in tree["epics"] for s in e.get("stories", []))])
            subtask_count = len([k for k in created_keys if any(st.get("jira_key") == k for e in tree["epics"] for s in e.get("stories", []) for st in s.get("subtasks", []))])
            
            return {
                "status": "success",
                "message": f"Successfully created {len(created_keys)} issues in project {project_key}",
                "created_keys": created_keys,
                "project_key": project_key,
                "session_id": request.session_id,
                "summary": {
                    "epics": epic_count,
                    "stories": story_count,
                    "subtasks": subtask_count
                }
            }
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"Error syncing to Jira: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to sync to Jira: {str(e)}"
        )


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "model": OLLAMA_MODEL}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

