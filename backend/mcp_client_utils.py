"""
MCP Client Utilities for Jira Integration
Handles connection to Jira MCP Server via stdio using uvx
"""
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Tuple, Dict, Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Jira credentials from .env
JIRA_BASE_URL = os.getenv("JIRA_BASE_URL")
JIRA_USER_EMAIL = os.getenv("JIRA_USER_EMAIL")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN")


@asynccontextmanager
async def create_mcp_session() -> AsyncGenerator[Tuple[Any, Any, ClientSession], None]:
    """
    Create and manage MCP session connection to Jira server using uvx
    Returns: (read, write, session) tuple
    Passes Jira credentials as command-line arguments to the MCP server
    """
    # Validate required environment variables
    if not JIRA_BASE_URL:
        raise ValueError(
            "JIRA_BASE_URL is not set. Please check your .env file and ensure "
            "JIRA_BASE_URL is defined."
        )
    if not JIRA_USER_EMAIL:
        raise ValueError(
            "JIRA_USER_EMAIL is not set. Please check your .env file and ensure "
            "JIRA_USER_EMAIL is defined."
        )
    if not JIRA_API_TOKEN:
        raise ValueError(
            "JIRA_API_TOKEN is not set. Please check your .env file and ensure "
            "JIRA_API_TOKEN is defined."
        )
    
    # Create stdio server parameters with uvx command
    # Pass credentials as command-line arguments
    server_params = StdioServerParameters(
        command="uvx",
        args=[
            "mcp-server-jira",
            "--jira-base-url", JIRA_BASE_URL,
            "--jira-token", JIRA_API_TOKEN
        ],
        env=os.environ.copy()  # Pass current env vars just in case
    )
    
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            # Initialize the session
            await session.initialize()
            
            yield (read, write, session)


async def get_jira_tools(session: ClientSession) -> Dict[str, Any]:
    """
    Get available Jira tools from MCP server
    Returns dictionary of tool names and their schemas
    """
    try:
        tools = await session.list_tools()
        return {tool.name: tool for tool in tools.tools}
    except Exception as e:
        print(f"Error listing tools: {e}")
        # Return a mock tool structure if listing fails
        return {
            "jira_create_issue": {
                "name": "jira_create_issue",
                "description": "Create a Jira issue"
            }
        }


async def create_jira_issue(
    session: ClientSession,
    project_key: str,
    summary: str,
    description: str,
    issue_type: str,
    parent_key: str = None,
    epic_key: str = None
) -> Dict[str, Any]:
    """
    Helper function to create a Jira issue via MCP
    """
    issue_data = {
        "project": {"key": project_key},
        "summary": summary,
        "description": description,
        "issuetype": {"name": issue_type}
    }
    
    if parent_key:
        issue_data["parent"] = {"key": parent_key}
    
    if epic_key:
        issue_data["customfield_10014"] = epic_key  # Epic Link
    
    if issue_type == "Epic":
        issue_data["customfield_10011"] = summary  # Epic Name
    
    try:
        result = await session.call_tool(
            "jira_create_issue",
            arguments=issue_data
        )
        return result
    except Exception as e:
        print(f"Error creating Jira issue: {e}")
        raise

