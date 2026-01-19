"""
CLI interface module - main entry point for the interactive CLI agent.
Handles user commands and orchestrates the agent workflow.
"""
from __future__ import annotations
import os, uuid
from rich.console import Console
from rich.prompt import Prompt

from langchain_openai import ChatOpenAI

from app.config import settings
from app.db import get_project_db
from memory.core import MemoryStore
from memory.preferences import PreferencesManager
from app.rag import ProjectRAG
from app.graph import build_graph
from app.logger import get_logger
from app.events import get_emitter, format_event_cli

# Initialize logger and console
logger = get_logger()
console = Console()

# Agent Activity Stream - display events to user
_trace_enabled = True

def _event_subscriber(event):
    """Display agent events to CLI user."""
    if _trace_enabled:
        console.print(f"[dim]{format_event_cli(event)}[/dim]")


def ensure_project_dir(project_name: str) -> str:
    """
    Ensure a project directory exists, creating it and parent directories if needed.
    
    This utility function creates the project directory structure if it doesn't
    already exist. It creates both the base data directory (from settings.data_dir)
    and the specific project subdirectory.
    
    The function is idempotent - calling it multiple times with the same project_name
    is safe and won't cause errors. It uses os.makedirs(..., exist_ok=True) which
    creates directories recursively and doesn't raise if they already exist.
    
    The created directory will be used to store:
    - SQLite database (project.sqlite3)
    - FAISS RAG index (rag_faiss/)
    - Any other project-specific files
    
    Args:
        project_name: The name/identifier of the project. This becomes the
                     subdirectory name. Should be a valid filesystem name (no
                     slashes, special chars). Examples: "myproject", "test", "api-docs"
        
    Returns:
        str: The full absolute or relative path to the project directory.
             Format: <settings.data_dir>/<project_name>
             Example: "data/projects/myproject"
        
    Side Effects:
        - Creates directory structure on filesystem if it doesn't exist
        - Logs directory creation/verification
        
    Example:
        >>> path = ensure_project_dir("myproject")
        >>> # Creates: data/projects/myproject/
        >>> # Returns: "data/projects/myproject"
    """
    logger.debug(f"Ensuring project directory exists: {project_name}")
    base = settings.data_dir
    os.makedirs(base, exist_ok=True)
    project_dir = os.path.join(base, project_name)
    os.makedirs(project_dir, exist_ok=True)
    logger.debug(f"Project directory ready: {project_dir}")
    return project_dir


def main():
    """
    Main entry point for the CLI agent - runs the interactive command loop.
    
    This function implements the main interactive loop of the CLI agent. It:
    1. Validates configuration (checks for OpenAI API key)
    2. Displays welcome message and command help
    3. Enters a loop that:
       - Prompts user for input
       - Parses and executes commands (/project, /new, /ingest, /exit)
       - Processes queries through the LangGraph workflow
       - Displays responses to the user
    
    Command Processing:
        - /project <name>: Switches to a project (creates if needed), starts new conversation
        - /new: Starts a new conversation thread in the current project
        - /ingest <text>: Adds text to the current project's RAG knowledge base
        - /exit: Exits the application gracefully
        - Any other input: Treated as a user query and processed through the agent
    
    Workflow for Queries:
        1. Validates project is selected
        2. Initializes project resources (DB, RAG, memory store)
        3. Builds LangGraph workflow
        4. Executes workflow with user input
        5. Displays assistant response
    
    Error Handling:
        - Missing API key: Shows error and exits
        - Database errors: Logged, user sees error message
        - LLM errors: Logged, user sees error message with retry suggestion
        - Keyboard interrupt (Ctrl+C): Caught, shows message, continues loop
    
    State Management:
        - project: Current project name (None until user selects one)
        - conversation_id: UUID for current conversation thread
        - Both reset when switching projects or starting new conversation
    
    Returns:
        None: This function runs until user types /exit or Ctrl+C, then returns
    
    Side Effects:
        - Reads from stdin (user input)
        - Writes to stdout (console output via Rich)
        - Creates project directories and files
        - Makes API calls to OpenAI (LLM + embeddings)
        - Reads/writes to SQLite databases
        - Reads/writes FAISS indexes
        - Writes to log file
    
    Example Usage:
        User types: /project myproj
        -> Switches to project "myproj"
        
        User types: /ingest Python is a programming language
        -> Adds text to RAG index
        
        User types: What is Python?
        -> Processes through agent, retrieves from RAG, generates response
        
        User types: /exit
        -> Exits application
    """
    logger.info("=" * 60)
    logger.info("CLI Agent starting")
    logger.info("=" * 60)
    
    # Check for API key
    if not settings.openai_api_key:
        logger.error("OPENAI_API_KEY not found in environment")
        console.print("[red]Missing OPENAI_API_KEY. Put it in .env[/red]")
        return

    # Display welcome message
    console.print("[bold]CLI Agent[/bold]")
    console.print("Type /help to see all commands.")
    console.print("Start by selecting a project: /project myproj")
    logger.info("CLI interface ready, waiting for user input")
    
    # Register event subscriber for Agent Activity Stream
    get_emitter().subscribe(_event_subscriber)

    # Initialize state
    project = None
    conversation_id = str(uuid.uuid4())
    logger.debug(f"Initial conversation ID: {conversation_id}")

    # Main command loop
    while True:
        try:
            # Get user input
            text = Prompt.ask("\n[cyan]You[/cyan]").strip()
            logger.debug(f"User input received: '{text[:50]}...' (len={len(text)})")
            
            if not text:
                logger.debug("Empty input, continuing")
                continue

            # Handle exit command
            if text.startswith("/exit"):
                logger.info("Exit command received, shutting down")
                console.print("[yellow]Goodbye![/yellow]")
                break

            # Handle project switch/create command
            if text.startswith("/project "):
                project = text.split(" ", 1)[1].strip()
                conversation_id = str(uuid.uuid4())
                logger.info(f"Switching to project: {project}")
                logger.debug(f"New conversation ID: {conversation_id}")
                console.print(f"[green]Switched to project:[/green] {project}")
                continue

            # Handle new conversation command
            if text.startswith("/new"):
                conversation_id = str(uuid.uuid4())
                logger.info(f"Starting new conversation: {conversation_id}")
                console.print(f"[green]New conversation:[/green] {conversation_id}")
                continue

            # Handle trace toggle (Agent Activity Stream)
            if text.startswith("/trace"):
                global _trace_enabled
                arg = text.split(" ", 1)[1].strip().lower() if " " in text else ""
                if arg == "on":
                    _trace_enabled = True
                    console.print("[green]Agent trace: ON[/green]")
                elif arg == "off":
                    _trace_enabled = False
                    console.print("[yellow]Agent trace: OFF[/yellow]")
                else:
                    status = "ON" if _trace_enabled else "OFF"
                    console.print(f"Agent trace is {status}. Use /trace on or /trace off")
                continue

            # Require project selection before processing queries
            if project is None:
                logger.warning("User attempted query without selecting project")
                console.print("[yellow]Pick a project first: /project <name>[/yellow]")
                continue

            # Set up project resources
            logger.debug(f"Processing query for project: {project}, conversation: {conversation_id[:8]}...")
            project_dir = ensure_project_dir(project)
            conn = get_project_db(project_dir).connect()
            store = MemoryStore(conn)
            prefs = PreferencesManager(project_dir)
            rag = ProjectRAG(project_dir, settings.openai_api_key)
            
            # Synced Smart Knowledge Logic
            if not getattr(rag, "_synced", False):
                knowledge_dir = settings.knowledge_dir
                if os.path.exists(knowledge_dir):
                    import hashlib
                    
                    # Calculate current fingerprint (filenames + mtime)
                    file_states = []
                    for root, _, files in os.walk(knowledge_dir):
                        for file in files:
                            if file.lower().endswith((".pdf", ".txt", ".md")):
                                path = os.path.join(root, file)
                                mtime = os.path.getmtime(path)
                                file_states.append(f"{file}:{mtime}")
                    
                    current_fp = hashlib.md5(",".join(sorted(file_states)).encode()).hexdigest()
                    stored_fp = store.get_metadata("knowledge_fingerprint")
                    
                    if current_fp != stored_fp:
                        logger.info(f"Knowledge changed (fp={current_fp[:8]}, stored={stored_fp}), syncing...")
                        count = 0
                        for root, _, files in os.walk(knowledge_dir):
                            for file in files:
                                if file.lower().endswith((".pdf", ".txt", ".md")):
                                    fp = os.path.join(root, file)
                                    try:
                                        content = ""
                                        if fp.lower().endswith(".pdf"):
                                            try:
                                                from pypdf import PdfReader
                                                reader = PdfReader(fp)
                                                content = "\n".join([page.extract_text() for page in reader.pages])
                                            except ImportError:
                                                continue
                                        else:
                                            with open(fp, "r", encoding="utf-8") as f:
                                                content = f.read()
                                        
                                        if content.strip():
                                            rag.ingest_texts([content], source=f"global:{file}")
                                            count += 1
                                    except Exception as e:
                                        logger.error(f"Failed to sync {file}: {e}")
                        
                        if count > 0:
                            logger.info(f"Synced {count} files, updating fingerprint")
                            console.print(f"[green]Synced {count} knowledge files (content changed)[/green]")
                        else:
                            logger.warning("Knowledge sync attempted but no files were successfully ingested")
                        
                        # Always persist fingerprint to prevent infinite sync loop
                        store.set_metadata("knowledge_fingerprint", current_fp)
                    else:
                        logger.debug("Knowledge fingerprint unchanged, skipping sync")
                        
                    rag._synced = True

            logger.debug("Project resources initialized")

            # Handle document ingestion command
            if text.startswith("/ingest "):
                payload = text.split(" ", 1)[1].strip()
                logger.info(f"Ingesting document (len={len(payload)})")
                try:
                    n = rag.ingest_texts([payload], source="cli")
                    logger.info(f"Successfully ingested {n} document chunk(s)")
                    console.print(f"[green]Ingested[/green] {n} doc chunk(s) into project RAG.")
                except Exception as e:
                    logger.error(f"Failed to ingest document: {e}", exc_info=True)
                    console.print(f"[red]Error ingesting document: {e}[/red]")
                continue

            # Handle file ingest command (supports .pdf, .txt, .md)
            if text.startswith("/ingest_file "):
                filepath = text.split(" ", 1)[1].strip().strip('"').strip("'")
                if not os.path.exists(filepath):
                    console.print(f"[red]File not found: {filepath}[/red]")
                    continue
                
                logger.info(f"Ingesting file: {filepath}")
                try:
                    content = ""
                    if filepath.lower().endswith(".pdf"):
                        from pypdf import PdfReader
                        reader = PdfReader(filepath)
                        content = "\n".join([page.extract_text() for page in reader.pages])
                        logger.debug(f"Extracted {len(content)} chars from PDF")
                    else:
                        with open(filepath, "r", encoding="utf-8") as f:
                            content = f.read()
                            
                    if not content.strip():
                        console.print("[yellow]File is empty or could not be read.[/yellow]")
                        continue
                        
                    n = rag.ingest_texts([content], source=f"file:{os.path.basename(filepath)}")
                    logger.info(f"Successfully ingested {n} chunks from {filepath}")
                    console.print(f"[green]Ingested[/green] {n} chunk(s) from file into RAG.")
                    
                except Exception as e:
                    logger.error(f"Failed to ingest file {filepath}: {e}", exc_info=True)
                    console.print(f"[red]Error ingesting file: {e}[/red]")
                continue

            # Memory Management Commands
            if text.startswith("/memory"):
                # Initialize organic mem if needed for this context
                if 'organic_mem' not in locals():
                     from memory.organic import OrganicMemory
                     organic_mem = OrganicMemory(project_dir, settings.openai_api_key, store)

                mems = store.list_active_memories(limit=20)
                if not mems:
                    console.print("[yellow]No active memories found.[/yellow]")
                else:
                    from rich.table import Table
                    table = Table(title="Organic Memories")
                    table.add_column("ID", style="cyan", width=4)
                    table.add_column("Content", style="white")
                    table.add_column("Source", style="magenta", width=8)
                    table.add_column("Type", style="green", width=8)
                    for m in mems:
                        table.add_row(str(m[0]), m[1][:100], m[3], m[2])
                    console.print(table)
                continue

            if text.startswith("/remember "):
                payload = text.split(" ", 1)[1].strip()
                if not payload:
                    continue
                
                if 'organic_mem' not in locals():
                     from memory.organic import OrganicMemory
                     organic_mem = OrganicMemory(project_dir, settings.openai_api_key, store)
                
                organic_mem.add_memory(payload, source="user")
                console.print(f"[green]Remembered:[/green] {payload}")
                continue

            if text.startswith("/forget "):
                payload = text.split(" ", 1)[1].strip()
                if 'organic_mem' not in locals():
                     from memory.organic import OrganicMemory
                     organic_mem = OrganicMemory(project_dir, settings.openai_api_key, store)

                try:
                    # Try by ID
                    mem_id = int(payload)
                    if organic_mem.forget_memory_by_id(mem_id):
                        console.print(f"[green]Forgot memory ID:[/green] {mem_id}")
                    else:
                         console.print(f"[red]Memory ID {mem_id} not found.[/red]")
                except ValueError:
                    # Try by content
                    if organic_mem.forget_memory(payload):
                         console.print(f"[green]Forgot memory:[/green] {payload}")
                    else:
                         console.print(f"[red]Memory not found.[/red]")
                continue
                
            # Handle help command
            if text.startswith("/help"):
                console.print("\n[bold]Available Commands:[/bold]")
                console.print("  /project <name>     - Switch to or create a project")
                console.print("  /new                - Start a new conversation thread")
                console.print("  /chats              - List recent conversations in current project")
                console.print("  /projects           - List all available projects")
                console.print("  /ingest <text>      - Add text to project memory")
                console.print("  /ingest_file <path> - Add file (pdf/txt) to memory")
                console.print("  /knowledge          - List global knowledge files")
                console.print("  /memory             - List active organic memories")
                console.print("  /remember <text>    - Manually add a specific memory")
                console.print("  /forget <id/text>   - Delete a memory by ID or content")
                console.print("  /trace on|off       - Toggle Agent Activity Stream")
                console.print("  /clear              - Clear the screen")
                console.print("  /exit               - Exit the agent")
                continue
                
            # Handle list projects
            if text.startswith("/projects"):
                if os.path.exists(settings.data_dir):
                    projects = [d for d in os.listdir(settings.data_dir) if os.path.isdir(os.path.join(settings.data_dir, d))]
                    console.print("\n[bold]Projects:[/bold]")
                    for p in projects:
                        console.print(f" - {p}")
                else:
                    console.print("[yellow]No projects directory found.[/yellow]")
                continue

            # Handle list chats
            if text.startswith("/chats"):
                try:
                    convos = store.get_conversations(limit=5)
                    console.print(f"\n[bold]Recent Chats (Project: {project}):[/bold]")
                    if not convos:
                        console.print("  (No conversations yet)")
                    for cid, _, summary in convos:
                        console.print(f" - [cyan]{cid[:8]}...[/cyan]: {summary}")
                except Exception as e:
                    console.print(f"[red]Error listing chats: {e}[/red]")
                continue

            # Handle list knowledge
            if text.startswith("/knowledge"):
                console.print("\n[bold]Global Knowledge Files:[/bold]")
                if os.path.exists(settings.knowledge_dir):
                    files = [f for f in os.listdir(settings.knowledge_dir) if f.lower().endswith((".pdf", ".txt", ".md"))]
                    if not files:
                        console.print("  (No files in data/knowledge)")
                    for f in files:
                        console.print(f" - {f}")
                else:
                    console.print("  (Knowledge directory empty)")
                continue

            # Handle clear screen
            if text.startswith("/clear"):
                console.clear()
                continue

            # Process user query through the agent workflow
            logger.info(f"Processing user query through agent workflow")
            logger.debug(f"Query: '{text[:100]}...'")
            
            try:
                # Initialize LLMs using Router
                from app.llms import build_llms
                llms = build_llms(settings)
                
                # Initialize Organic Memory
                from memory.organic import OrganicMemory
                organic_mem = OrganicMemory(project_dir, settings.openai_api_key, store)
                
                graph = build_graph(
                    llms, store, rag, prefs,
                    settings.recent_turns,
                    settings.summary_trigger_chars,
                    project_dir,
                    organic_memory=organic_mem
                )
                logger.debug("Graph built and ready")

                # Prepare state for graph execution
                state = {
                    "conversation_id": conversation_id,
                    "user_input": text,
                    "retrieved": "",
                    "summary": "",
                    "recent": [],
                    "answer": "",
                }
                logger.debug("State prepared, invoking graph")

                # Execute the workflow
                out = graph.invoke(state)
                logger.info("Graph execution completed successfully")
                logger.debug(f"Response length: {len(out.get('answer', ''))}")

                # Display response
                console.print("\n[magenta]Assistant[/magenta]")
                console.print(out["answer"])
                logger.debug("Response displayed to user")
                
            except Exception as e:
                logger.error(f"Error processing query: {e}", exc_info=True)
                console.print(f"[red]Error: {e}[/red]")
                console.print("[yellow]Please try again or check logs for details.[/yellow]")
                
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
            console.print("\n[yellow]Interrupted. Use /exit to quit.[/yellow]")
        except Exception as e:
            logger.error(f"Unexpected error in main loop: {e}", exc_info=True)
            console.print(f"[red]Unexpected error: {e}[/red]")
    
    logger.info("CLI Agent shutting down")
    logger.info("=" * 60)

