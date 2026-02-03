"""
CLI interface module - main entry point for the interactive CLI agent.
Handles user commands and orchestrates the agent workflow.
"""
from __future__ import annotations
import os
import json
import uuid
import shutil
import hashlib
import difflib
from typing import Optional, List
from contextlib import contextmanager

from rich.console import Console
from rich.prompt import Prompt
from rich.table import Table

from app.config import settings
from app.db import get_project_db
from memory.core import MemoryStore
from memory.preferences import PreferencesManager
from app.rag import ProjectRAG
from app.graph import build_graph
from app.logger import get_logger
from app.events import get_emitter, format_event_cli
from memory.organic import OrganicMemory
from app.repositories import ProjectManager, ChatManager, DEFAULT_PROJECT_NAME
from app.repositories import ProjectManager, ChatManager, DEFAULT_PROJECT_NAME
from app.usage import UsageGuard, UnitType, UserTier
from app.security import validate_file_type, safe_join, audit_log
from app.system_db import init_system_db, get_system_conn
from app.context import set_user_id, set_project_dir, set_conversation_id

logger = get_logger()
console = Console()

_trace_enabled = True




class CLIContext:
    """Holds the state of the current CLI session."""
    def __init__(self):
        self.project: Optional[str] = None
        self.conversation_id: str = ""
        self.pending_attachments: List[str] = []
        self.project_dir: Optional[str] = None
        self.user_id: str = "local_user"
        self.tier: UserTier = UserTier.FREE
        self.thinking_mode: bool = False
        
        # Initialize System DB
        init_system_db()
        self._load_user()
        
        # Initialize default project
        ProjectManager.ensure_default_project()
        
    def _load_user(self):
        """Load or create current user details from SystemDB."""
        # For local CLI, we default to 'local_user' but this could read from config/env
        env_user = os.getenv("SMA_USER", "local_user")
        
        conn = get_system_conn()
        try:
            # Ensure user exists
            conn.execute("""
                INSERT OR IGNORE INTO users (id, username, tier)
                VALUES (?, ?, ?)
            """, (env_user, "Local User", "free"))
            conn.commit()
            
            # Fetch details
            cur = conn.execute("SELECT id, tier FROM users WHERE id = ?", (env_user,))
            row = cur.fetchone()
            if row:
                self.user_id = row[0]
                try:
                    self.tier = UserTier(row[1])
                except ValueError:
                    self.tier = UserTier.FREE
            else:
                self.user_id = env_user
                self.tier = UserTier.FREE
        except Exception as e:
            logger.error(f"Failed to load user: {e}")
        finally:
            conn.close()
            
        # Set context var
        set_user_id(self.user_id)
        
    def set_project(self, name: str):
        self.project = name
        self.project_dir = ProjectManager.get_project_path(name)
        # Reset conversation when switching projects
        self.conversation_id = ""
        set_conversation_id(None)
        
        # Set context var
        if self.project_dir:
            set_project_dir(self.project_dir)

    def set_chat(self, conversation_id: str):
        self.conversation_id = conversation_id
        set_conversation_id(conversation_id)


class CLIAgent:
    """Encapsulates CLI logic and command handlers."""
    
    def __init__(self):
        self.ctx = CLIContext()
        get_emitter().subscribe(self._on_event)
        self._status_stack: List = []
        
        # Initialize Global Knowledge Store ONCE at startup
        from app.rag import GlobalRAG
        self._global_rag = GlobalRAG(settings.openai_api_key)
        try:
            with self._loading("Loading global knowledge..."):
                count = self._global_rag.ingest_knowledge_files()
            if count > 0 and settings.cli_verbose:
                console.print(f"[green]Loaded {count} knowledge chunks.[/green]")
        except Exception as e:
            logger.warning(f"Failed to load global knowledge: {e}")
            self._global_rag = None
        
    def start(self):
        """Main loop."""
        self._print_welcome()
        
        while True:
            try:
                text = Prompt.ask("\n[cyan]You[/cyan]").strip()
                if not text: continue
                
                if not text: continue
                
                text = self._normalize_command(text)
                
                if text.startswith("/"):
                    if not self._handle_command(text):
                        break # Exit signal
                else:
                    self._handle_query(text)

            except KeyboardInterrupt:
                console.print("\n[yellow]Interrupted. Use /exit to quit.[/yellow]")
            except Exception as e:
                logger.error(f"Loop error: {e}", exc_info=True)
                console.print(f"[red]Error: {e}[/red]")

    def _normalize_command(self, text: str) -> str:
        """Normalize input text to handle typos and aliases."""
        # Correction for common double-slash typo (e.g. //memory)
        if text.startswith("//"):
            text = "/" + text.lstrip("/")
            
        # Correction for 'cd' commands (user habit)
        if text.lower().startswith("cd "):
            parts = text.strip().split()
            if len(parts) >= 3 and parts[1] == "project":
                 # cd project 001 -> /project 001
                 text = f"/project {parts[2]}"
            elif len(parts) == 2:
                 # cd 001 -> /project 001 (assuming project context switch)
                 text = f"/project {parts[1]}"
                 
        return text

    def _print_welcome(self):
        logger.info("CLI Agent starting")
        if not settings.openai_api_key:
            console.print("[red]Missing OPENAI_API_KEY. Put it in .env[/red]")
            return
        if settings.cli_verbose:
            console.print("[bold]CLI Agent[/bold]")
            console.print("Type /help to see all commands.")
            console.print("Start by selecting a project: /project myproj")

    @contextmanager
    def _loading(self, message: str = "Processing..."):
        if not settings.cli_loading_animation:
            yield
            return
        status = console.status(f"[dim]{message}[/dim]", spinner="dots")
        self._status_stack.append(status)
        with status:
            try:
                yield
            finally:
                self._status_stack.pop()

    def _handle_command(self, text: str) -> bool:
        """Process slash commands. Returns False if exit requested."""
        if text.startswith("/exit"):
            console.print("[yellow]Goodbye![/yellow]")
            return False
            
        cmd, *rest = text.split(" ", 1)
        # Parse args into list, handling quotes safely? 
        # For simplicity, split by space but maybe keeping rest as single arg for some?
        # The new contract is: handlers accept (args: list[str])
        
        # Basic splitting
        import shlex
        try:
            raw_args = rest[0] if rest else ""
            args_list = shlex.split(raw_args)
        except ValueError:
            # Fallback for simple split if quotes unbalanced
            args_list = rest[0].split() if rest else []
        
        handlers = {
            "/project": self.cmd_project,
            "/new": self.cmd_new,
            "/help": self.cmd_help,
            "/new": self.cmd_new,
            "/help": self.cmd_help,
            "/projects": self.cmd_projects,
            "/thinking": self.cmd_thinking,
            "/chats": self.cmd_chats,
            "/chat": self.cmd_chat_select,
            "/rename": self.cmd_rename,
            "/delete_chat": self.cmd_delete_chat,
            "/ingest": self.cmd_ingest,
            "/ingest_file": self.cmd_ingest_file,
            "/attach": self.cmd_attach,
            "/memory": self.cmd_memory,
            "/remember": self.cmd_remember,
            "/forget": self.cmd_forget,
            "/knowledge": self.cmd_knowledge,
            "/trace": self.cmd_trace,
            "/clear": self.cmd_clear,
            "/usage": self.cmd_usage,
            # Utility tools
            "/convert": self.cmd_convert,
            "/resize": self.cmd_resize,
            "/pdf_text": self.cmd_pdf_text,
            # Auth
            "/login": self.cmd_login,
            "/register": self.cmd_register,
            "/balance": self.cmd_balance,
            "/logout": self.cmd_logout,
            "/profile": self.cmd_profile,
            "/logs": self.cmd_logs,
            "/context": self.cmd_context
        }
        
        handler = handlers.get(cmd)
        if handler:
            try:
                # Call with list of args
                handler(args_list)
            except Exception as e:
                console.print(f"[red]Command error: {e}[/red]")
                logger.error(f"Command failed: {cmd} {args_list}", exc_info=True)
        else:
            # Fuzzy match attempt
            all_cmds = list(handlers.keys())
            matches = difflib.get_close_matches(cmd, all_cmds, n=1, cutoff=0.6)
            if matches:
                console.print(f"[red]Unknown command: {cmd}. Did you mean [bold]{matches[0]}[/bold]?[/red]")
            else:
                console.print(f"[red]Unknown command: {cmd}. Type /help for a list of commands.[/red]")
            
        return True

    # --- Commands ---

    def cmd_project(self, args: list[str]):
        """Switch to a project. Creates it if not exists (owned by you)."""
        if not args:
            console.print("[yellow]Usage: /project <name>[/yellow]")
            return

        name = args[0]
        user_id = self.ctx.user_id
        
        # 1. Try to access (Existing or Legacy)
        if ProjectManager.check_access(name, user_id):
            self.ctx.set_project(name)
            console.print(f"[green]Switched to project:[/green] {name}")
            logger.info(f"Switched project: {name} (User: {user_id})")
            return

        # 2. Check if locked (exists but check_access failed)
        path = ProjectManager.get_project_path(name)
        if os.path.exists(path):
            console.print(f"[bold red]Access Denied[/bold red]: Project '{name}' belongs to another user.")
            return
            
        # 3. Create New
        ProjectManager.create_project(name, user_id)
        self.ctx.set_project(name)
        console.print(f"[green]Created new project:[/green] {name}")
        logger.info(f"Created project: {name} (Owner: {user_id})")

    def cmd_new(self, args: list[str]):
        """Start a new named chat in the current project."""
        name = "Untitled Chat"
        if args:
            name = " ".join(args)
              
        # Determine project (use default if none selected)
        proj = self.ctx.project or DEFAULT_PROJECT_NAME
        mgr = ChatManager(proj)
        
        cid = mgr.create_chat(name)
        
        # Update context
        if not self.ctx.project:
            self.ctx.set_project(DEFAULT_PROJECT_NAME)
        
        self.ctx.set_chat(cid)
        console.print(f"[green]Started new chat:[/green] '{name}' (ID: {cid[:8]}) in project '{proj}'")

    def cmd_help(self, _):
        console.print("\n[bold]Available Commands:[/bold]")
        cmds = [
            ("/project <name>", "Switch/create project"),
            ("/new <name>", "Start new named chat (in current project)"),
            ("/chats", "List chats in current project"),
            ("/chat <id>", "Resume a chat by ID"),
            ("/rename <id> <name>", "Rename a chat"),
            ("/projects", "List all projects"),
            ("/ingest <text>", "Add text to memory"),
             # ... (rest stays same)
            ("/ingest_file <path>", "Add file (pdf/txt)"),
            ("/attach <path>", "Attach image to next message"),
            ("/knowledge", "List global knowledge"),
            ("/memory", "List active memories"),
            ("/remember <text>", "Add specific memory"),
            ("/forget <id>", "Remove memory"),
            ("/trace on|off", "Toggle logs"),
            ("/clear", "Clear screen"),
            ("/usage", "Show usage limits"),
            # Utility tools
            ("/convert <path> --to png", "Convert image format"),
            ("/resize <path> --max 2048", "Resize image"),
            ("/thumbnail <path>", "Create thumbnail"),
            ("/pdf_text <path> --pages 1-3", "Extract text from PDF"),
            ("/login <user> <pass>", "Login"),
            ("/register <user> <pass>", "Register"),
            ("/profile", "View/manage profile"),
            ("/balance", "Check credits"),
            ("/exit", "Exit")
        ]
        for cmd, desc in cmds:
            console.print(f"  {cmd:<20} - {desc}")

    def cmd_projects(self, _):
        projects = ProjectManager.list_projects()
        console.print("\n[bold]Projects:[/bold]")
        if not projects:
            console.print("  (No projects found)")
        for p in projects:
            prefix = "*" if p == self.ctx.project else " "
            console.print(f" {prefix} {p}")

    def cmd_chats(self, _):
        proj_name = self.ctx.project or DEFAULT_PROJECT_NAME
        mgr = ChatManager(proj_name)
        chats = mgr.list_chats()
        
        console.print(f"\n[bold]Chats in '{proj_name}':[/bold]")
        if not chats:
            console.print("  (No chats found)")
        
        for cid, name, created in chats:
            active = "*" if cid == self.ctx.conversation_id else " "
            console.print(f" {active} [cyan]{cid[:8]}[/cyan]: {name} [dim]({created})[/dim]")

    def cmd_chat_select(self, args: list[str]):
        if not args:
             console.print("[yellow]Usage: /chat <id_fragment>[/yellow]")
             return
             
        cid_fragment = args[0]
        proj_name = self.ctx.project or DEFAULT_PROJECT_NAME
        mgr = ChatManager(proj_name)
        chats = mgr.list_chats(limit=100)
        
        # Find match
        match = None
        for c in chats:
            if c[0].startswith(cid_fragment):
                match = c
                break
        
        if match:
            self.ctx.set_project(proj_name) # Ensure context set
            self.ctx.set_chat(match[0])
            console.print(f"[green]Resumed chat:[/green] '{match[1]}'")
        else:
            console.print(f"[red]Chat ID starting with '{cid_fragment}' not found in {proj_name}.[/red]")

    def cmd_rename(self, args: list[str]):
        if len(args) < 2:
            console.print("[yellow]Usage: /rename <id> <new_name>[/yellow]")
            return
        
        cid_frag = args[0]
        new_name = " ".join(args[1:])
        
        proj_name = self.ctx.project or DEFAULT_PROJECT_NAME
        mgr = ChatManager(proj_name)
        
        # Resolve ID (quick & dirty)
        chats = mgr.list_chats(limit=100)
        full_cid = next((c[0] for c in chats if c[0].startswith(cid_frag)), None)
        
        if full_cid:
            mgr.rename_chat(full_cid, new_name)
            console.print(f"[green]Renamed chat to:[/green] {new_name}")
        else:
             console.print("[red]Chat not found.[/red]")

    def cmd_delete_chat(self, args: list[str]):
         if not args: return
         
         cid_frag = args[0]
         proj_name = self.ctx.project or DEFAULT_PROJECT_NAME
         mgr = ChatManager(proj_name)
         
         chats = mgr.list_chats(limit=100)
         full_cid = next((c[0] for c in chats if c[0].startswith(cid_frag)), None)
         
         if full_cid:
            mgr.delete_chat(full_cid)
            console.print(f"[green]Deleted chat {full_cid[:8]}[/green]")
            if self.ctx.conversation_id == full_cid:
                self.ctx.conversation_id = "" # Clear active
         else:
             console.print("[red]Chat not found.[/red]")

    def cmd_ingest(self, args: list[str]):
        if not self._require_project(): return
        if not args:
            console.print("[yellow]Usage: /ingest <text>[/yellow]")
            return
        
        text = " ".join(args)
        rag = ProjectRAG(self.ctx.project_dir, settings.openai_api_key)
        with self._loading("Ingesting knowledge..."):
            n = rag.ingest_texts([text], source="cli")
        console.print(f"[green]Ingested[/green] {n} chunks.")

    def cmd_ingest_file(self, args: list[str]):
        if not self._require_project(): return
        if not args:
             console.print("[yellow]Usage: /ingest_file <path>[/yellow]")
             return
             
        path = args[0].strip('"\'')
        try:
            validate_file_type(path)
        except ValueError as e:
            console.print(f"[red]{e}[/red]")
            return

        if not os.path.exists(path):
            console.print(f"[red]File not found: {path}[/red]")
            return
        
        content = ""
        try:
            if path.lower().endswith(".pdf"):
                from pypdf import PdfReader
                reader = PdfReader(path)
                content = "\n".join([page.extract_text() for page in reader.pages])
            else:
                # Resilient text file reading with encoding fallback
                with open(path, "rb") as f:
                    raw = f.read()
                try:
                    content = raw.decode("utf-8")
                except UnicodeDecodeError:
                    try:
                        content = raw.decode("utf-16")
                    except UnicodeDecodeError:
                        content = raw.decode("latin-1", errors="ignore")
            
            rag = ProjectRAG(self.ctx.project_dir, settings.openai_api_key)
            with self._loading("Ingesting file..."):
                n = rag.ingest_texts([content], source=f"file:{os.path.basename(path)}")
            
            audit_log.log_event("FILE_INGEST", details={"file": path, "chunks": n, "project": self.ctx.project})
            console.print(f"[green]Ingested[/green] {n} chunks from {path}")
        except Exception as e:
            console.print(f"[red]Ingest failed: {e}[/red]")

    def cmd_attach(self, args: list[str]):
        if not self._require_project(): return
        if not args:
             console.print("[yellow]Usage: /attach <path>[/yellow]")
             return
             
        path = args[0].strip('"\'')
        try:
            validate_file_type(path)
        except ValueError as e:
            console.print(f"[red]{e}[/red]")
            return

        if not os.path.exists(path):
            console.print(f"[red]File not found: {path}[/red]")
            return
            
        dest = safe_join(self.ctx.project_dir, "uploads", os.path.basename(path))
        with self._loading("Attaching file..."):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(path, dest)
        
        audit_log.log_event("FILE_ATTACH", details={"source": path, "dest": dest, "project": self.ctx.project})
        self.ctx.pending_attachments.append(dest)
        console.print(f"[green]Attached {os.path.basename(path)}[/green]")

    def cmd_memory(self, _):
        if not self._require_project(): return
        om = self._get_organic_memory()
        mems = om.store.list_active_memories(limit=20)
        
        if not mems:
            console.print("[yellow]No active memories.[/yellow]")
            return
            
        table = Table(title="Organic Memories")
        table.add_column("ID", style="cyan", width=4)
        table.add_column("Content", style="white")
        table.add_column("Type", style="green")
        for m in mems:
            table.add_row(str(m[0]), m[1][:100], m[2])
        console.print(table)

    def cmd_remember(self, args: list[str]):
        if not self._require_project(): return
        if not args: return
        
        text = " ".join(args)
        self._get_organic_memory().add_memory(text, source="user")
        console.print(f"[green]Remembered:[/green] {text}")

    def cmd_forget(self, args: list[str]):
        if not self._require_project(): return
        if not args: return
        arg = args[0]
        om = self._get_organic_memory()
        try:
            if om.forget_memory_by_id(int(arg)):
                console.print(f"[green]Forgot memory ID:[/green] {arg}")
            else:
                console.print("[red]ID not found.[/red]")
        except ValueError:
            if om.forget_memory(arg):
                console.print(f"[green]Forgot:[/green] {arg}")
            else:
                console.print("[red]Not found.[/red]")

    def cmd_knowledge(self, _):
        """Show available knowledge sources."""
        from rich.table import Table
        
        # 1. Global Knowledge Files
        console.print("\n[bold]Global Knowledge Files:[/bold]")
        if os.path.exists(settings.knowledge_dir):
            files = [f for f in os.listdir(settings.knowledge_dir) 
                    if f.lower().endswith((".pdf", ".txt", ".md"))]
            if files:
                for f in files: 
                    size = os.path.getsize(os.path.join(settings.knowledge_dir, f))
                    console.print(f"  - {f} ({size // 1024}KB)")
            else:
                console.print("  (No files)")
        else:
            console.print("  (Directory not found)")
        
        # 2. Project Knowledge (RAG Index)
        if self.ctx.project_dir:
            console.print(f"\n[bold]Project Knowledge ({self.ctx.project}):[/bold]")
            
            # Check if index exists
            rag_index_dir = os.path.join(self.ctx.project_dir, "rag_index")
            if os.path.exists(rag_index_dir):
                try:
                    # Count files in the index directory
                    index_files = os.listdir(rag_index_dir)
                    console.print(f"  - Index files: {len(index_files)}")
                    console.print(f"  - Index path: {rag_index_dir}")
                except Exception as e:
                    console.print(f"  - Index exists but couldn't read: {e}")
            else:
                console.print("  (No RAG index - use /ingest or /ingest_file to add)")
        else:
            console.print("\n[yellow]Select a project to see project knowledge.[/yellow]")


    def cmd_trace(self, args: list[str]):
        global _trace_enabled
        if not args:
             console.print(f"Trace is {'ON' if _trace_enabled else 'OFF'}")
             return
             
        arg = args[0]
        if arg == "on": 
            _trace_enabled = True
        elif arg == "off": 
            _trace_enabled = False
        
        console.print(f"Trace is {'ON' if _trace_enabled else 'OFF'}")

    def cmd_clear(self, _):
        console.clear()

    def cmd_logs(self, args: list[str]):
        """View structured logs. Usage: /logs [agent|llm|tools|errors] [lines]"""
        from pathlib import Path
        
        category = "agent"  # Default
        lines = 30  # Default lines to show
        
        if args:
            if args[0] in ["agent", "llm", "tools", "errors"]:
                category = args[0]
                if len(args) > 1:
                    try:
                        lines = int(args[1])
                    except ValueError:
                        pass
            else:
                try:
                    lines = int(args[0])
                except ValueError:
                    console.print(f"[yellow]Usage: /logs [agent|llm|tools|errors] [lines][/yellow]")
                    return
        
        log_dir = Path("logs") / category
        if not log_dir.exists():
            console.print(f"[yellow]No logs found for '{category}'[/yellow]")
            return
        
        # Get today's log file
        from datetime import datetime
        today = datetime.now().strftime("%Y-%m-%d")
        log_file = log_dir / f"{today}.log"
        
        if not log_file.exists():
            # Try to find most recent log
            files = sorted(log_dir.glob("*.log"), reverse=True)
            if files:
                log_file = files[0]
            else:
                console.print(f"[yellow]No log files in '{category}'[/yellow]")
                return
        
        console.print(f"\n[bold cyan]📋 {category.upper()} Logs ({log_file.name})[/bold cyan]\n")
        
        try:
            with open(log_file, "r", encoding="utf-8") as f:
                content = f.readlines()
            
            # Show last N lines
            for line in content[-lines:]:
                # Syntax highlighting for common patterns
                line = line.rstrip()
                if "ERROR" in line or "❌" in line:
                    console.print(f"[red]{line}[/red]")
                elif "STEP:" in line or "🎯" in line or "🔍" in line:
                    console.print(f"[cyan]{line}[/cyan]")
                elif "LLM" in line or "🧠" in line:
                    console.print(f"[magenta]{line}[/magenta]")
                elif "TOOL" in line or "🛠" in line:
                    console.print(f"[yellow]{line}[/yellow]")
                elif "===" in line or "---" in line:
                    console.print(f"[dim]{line}[/dim]")
                else:
                    console.print(line)
                    
        except Exception as e:
            console.print(f"[red]Error reading logs: {e}[/red]")

    def cmd_usage(self, _):
        proj_name = self.ctx.project or DEFAULT_PROJECT_NAME
        proj_dir = ProjectManager.get_project_path(proj_name)
        
        guard = UsageGuard(proj_dir, user_id=self.ctx.user_id, tier=self.ctx.tier)
        status = guard.get_status()
        
        console.print(f"\n[bold]Usage Status (Last 24h) - User: {self.ctx.user_id}[/bold]")

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Unit")
        table.add_column("Used")
        table.add_column("Limit")
        table.add_column("Remaining")
        
        for k, v in status.items():
            style = "green" if v['remaining'] > 0 else "red"
            table.add_row(k, str(v['used']), str(v['limit']), f"[{style}]{v['remaining']}[/{style}]")
            
        console.print(table)

    def cmd_balance(self, _):
        """Show current credit balance."""
        # Use system DB via UsageGuard
        guard = UsageGuard(user_id=self.ctx.user_id, tier=self.ctx.tier)
        status = guard.get_status()
        
        balance = status.get("credits", {}).get("balance", 0.0)
        tier = status.get("credits", {}).get("tier", "unknown")
        date = status.get("credits", {}).get("last_renewal", "N/A")
        
        console.print(f"\n[bold]Credit Balance ({self.ctx.user_id}):[/bold] {balance} credits")
        console.print(f"[dim]Plan: {tier} | Resets: {date}[/dim]")

    def cmd_login(self, args: list[str]):
        """Login: /login <username> <password>"""
        if len(args) != 2:
            console.print("[yellow]Usage: /login <username> <password>[/yellow]")
            return
            
        username, password = args[0], args[1]
        from app.auth import AuthManager
        
        user_id = AuthManager.authenticate_user(username, password)
        if user_id:
            self.ctx.user_id = user_id
            # Reload tier
            conn = get_system_conn()
            tier_row = conn.execute("SELECT tier FROM users WHERE id=?", (user_id,)).fetchone()
            conn.close()
            
            if tier_row:
                try:
                    self.ctx.tier = UserTier(tier_row[0])
                except ValueError:
                    self.ctx.tier = UserTier.FREE
            
            # Update global context
            set_user_id(user_id)
            os.environ["SMA_USER"] = user_id # Persist for session?
            
            console.print(f"[green]Logged in as {username} ({user_id})[/green]")
        else:
            console.print("[red]Login failed. Invalid credentials.[/red]")

    def cmd_register(self, args: list[str]):
        """Register: /register <username> <password> [tier=free]"""
        if len(args) < 2:
            console.print("[yellow]Usage: /register <username> <password> [tier][/yellow]")
            return
            
        username, password = args[0], args[1]
        tier = args[2] if len(args) > 2 else "free"
        
        from app.auth import AuthManager
        
        user_id = AuthManager.register_user(username, password, tier)
        if user_id:
            console.print(f"[green]Registered {username} successfully![/green]")
            console.print("Use /login to sign in.")
        else:
            console.print("[red]Registration failed.[/red]")

    def cmd_logout(self, _):
        """Logout current user."""
        self.ctx.user_id = "local_user"
        self.ctx.tier = UserTier.FREE
        set_user_id("local_user")
        console.print("[green]Logged out.[/green]")

    def cmd_profile(self, args: list[str]):
        """
        View or manage user profile.
        Usage: 
            /profile              - View profile
            /profile name <new>   - Update display name
            /profile tier         - Show tier details
        """
        from app.auth import AuthManager
        
        user_id = self.ctx.user_id
        
        if not args:
            # View profile
            profile = AuthManager.get_profile(user_id)
            if not profile:
                console.print("[red]Profile not found.[/red]")
                return
            
            console.print(f"\n[bold]User Profile[/bold]")
            console.print(f"  [cyan]ID:[/cyan] {profile['user_id']}")
            console.print(f"  [cyan]Username:[/cyan] {profile['username']}")
            console.print(f"  [cyan]Tier:[/cyan] {profile['tier']}")
            console.print(f"  [cyan]Credits:[/cyan] {profile['credit_balance']:.2f}")
            console.print(f"  [cyan]Total Purchased:[/cyan] {profile['total_purchased']:.2f}")
            console.print(f"  [cyan]Member Since:[/cyan] {profile['created_at']}")
            if profile['plan_start']:
                console.print(f"  [cyan]Plan Start:[/cyan] {profile['plan_start']}")
            if profile['last_renewal']:
                console.print(f"  [cyan]Last Renewal:[/cyan] {profile['last_renewal']}")
            return
        
        subcommand = args[0].lower()
        
        if subcommand == "name":
            if len(args) < 2:
                console.print("[yellow]Usage: /profile name <new_name>[/yellow]")
                return
            new_name = " ".join(args[1:])
            if AuthManager.update_username(user_id, new_name):
                console.print(f"[green]Display name updated to:[/green] {new_name}")
            else:
                console.print("[red]Failed to update name.[/red]")
                
        elif subcommand == "tier":
            profile = AuthManager.get_profile(user_id)
            console.print(f"\n[bold]Tier Details[/bold]")
            console.print(f"  [cyan]Current Tier:[/cyan] {profile.get('tier', 'free')}")
            console.print(f"  [cyan]Plan Start:[/cyan] {profile.get('plan_start', 'N/A')}")
            console.print(f"  [cyan]Last Renewal:[/cyan] {profile.get('last_renewal', 'N/A')}")
            console.print("\n[dim]Use /balance to check credit balance.[/dim]")
            
        else:
            console.print("[yellow]Usage: /profile [name <new>|tier][/yellow]")

    # --- Utility Tool Commands ---

    def cmd_convert(self, args: list[str]):
        """Convert image format. Usage: /convert <path> --to png"""
        if not self._require_project(): return
        
        # Reconstruct to parse safely
        full_args = " ".join(args)
        parts = full_args.split("--to")
        if len(parts) != 2:
            console.print("[yellow]Usage: /convert <path> --to <format>[/yellow]")
            console.print("[dim]Formats: png, jpg, webp, gif[/dim]")
            return
        
        path = parts[0].strip().strip('"\'')
        fmt = parts[1].strip()

        
        from app.tools.image_utils import convert_format
        
        try:
            with self._loading("Converting image..."):
                result = convert_format(path, fmt, self.ctx.project_dir, user_id=self.ctx.user_id)
            if "error" in result:

                console.print(f"[red]{result['error']}[/red]")
            else:
                console.print(f"[green]Converted![/green]")
                console.print(f"  Output: {result['output_path']}")
                console.print(f"  Size: {result['bytes_before']} → {result['bytes_after']} bytes")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

    def cmd_resize(self, args: list[str]):
        """Resize image. Usage: /resize <path> --max 2048"""
        if not self._require_project(): return
        
        full_args = " ".join(args)
        parts = full_args.split("--max")
        if len(parts) != 2:
            console.print("[yellow]Usage: /resize <path> --max <dimension>[/yellow]")
            return
        
        path = parts[0].strip().strip('"\'')
        try:
            max_dim = int(parts[1].strip())
        except ValueError:
            console.print("[red]Max dimension must be a number[/red]")
            return
        
        from app.tools.image_utils import resize_image
        
        try:
            with self._loading("Resizing image..."):
                result = resize_image(
                    path, 
                    self.ctx.project_dir, 
                    user_id=self.ctx.user_id, 
                    max_dimension=max_dim
                )
            if "error" in result:
                console.print(f"[red]{result['error']}[/red]")
            else:
                console.print(f"[green]Resized![/green]")
                console.print(f"  Output: {result['output_path']}")
                console.print(f"  Size: {result['original_size']} → {result['new_size']}")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

    def cmd_thumbnail(self, args: list[str]):
        """Create thumbnail. Usage: /thumbnail <path>"""
        if not self._require_project(): return
        if not args:
             console.print("[yellow]Usage: /thumbnail <path>[/yellow]")
             return
             
        path = args[0].strip('"\'')
        if not path:
            console.print("[yellow]Usage: /thumbnail <path>[/yellow]")
            return
        
        from app.tools.image_utils import create_thumbnail
        
        try:
            with self._loading("Creating thumbnail..."):
                result = create_thumbnail(path, self.ctx.project_dir, user_id=self.ctx.user_id)
            if "error" in result:
                console.print(f"[red]{result['error']}[/red]")
            else:
                console.print(f"[green]Thumbnail created![/green]")
                console.print(f"  Output: {result['output_path']}")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

    def cmd_thinking(self, args: list[str]):
        """Enable or disable live reasoning display: /thinking on|off"""
        if not args:
            state = "ON" if self.ctx.thinking_mode else "OFF"
            console.print(f"[bold]Thinking Mode is {state}[/bold]")
            return
            
        mode = args[0].lower()
        if mode == "on":
            self.ctx.thinking_mode = True
            console.print("[bold green]Thinking Mode ENABLED[/bold green]")
        elif mode == "off":
            self.ctx.thinking_mode = False
            console.print("[bold red]Thinking Mode DISABLED[/bold red]")
        else:
            console.print("[red]Usage: /thinking on|off[/red]")

    def cmd_context(self, args: list[str]):
        """Debug: Dump current agent context (summary, recent messages, memories)"""
        if not self.ctx.project_dir:
            console.print("[red]No project selected.[/red]")
            return

        from memory.core import MemoryStore
        from memory.organic import OrganicMemory
        import tiktoken
        
        # Initialize Stores
        # Initialize Stores
        db_path = os.path.join(self.ctx.project_dir, "project.sqlite3")
        store = MemoryStore(db_path)
        organic_memory = OrganicMemory(self.ctx.project_dir, settings.openai_api_key, store)
        cid = self.ctx.conversation_id
        
        # Fetch Data
        summary = store.get_summary(cid) or "No summary yet."
        recent_messages = store.get_recent(cid, limit=5)
        pinned = store.get_user_pinned_memories(self.ctx.user_id)
        
        # Token Estimation (approx or tiktoken)
        try:
            import tiktoken
            enc = tiktoken.get_encoding("cl100k_base")
            def count_tokens(text): return len(enc.encode(text))
        except ImportError:
            # Fallback estimation
            def count_tokens(text): return len(text) // 4
            
        summary_tokens = count_tokens(summary)
        msg_tokens = sum(count_tokens(m.content) for m in recent_messages)
        
        # UI Display
        console.print(f"\n[bold underline]Context Inspection: {cid}[/bold underline]")
        
        console.print(f"\n[bold cyan]1. Summary ({summary_tokens} tokens)[/bold cyan]")
        console.print(f"[italic]{summary}[/italic]")
        
        console.print(f"\n[bold cyan]2. Recent Messages (Last {len(recent_messages)}) ({msg_tokens} tokens)[/bold cyan]")
        for m in recent_messages:
            role_color = "green" if m.type == "human" else "blue"
            console.print(f"[{role_color}]{m.type.upper()}: {m.content[:100]}...[/{role_color}]")
            
        console.print(f"\n[bold cyan]3. Pinned Memories ({len(pinned)})[/bold cyan]")
        for p in pinned:
            console.print(f"- {p.content}")
            
        console.print("\n[dim]See data/prompts.log for detailed LLM inputs.[/dim]")

    def _on_event(self, event):
        """Handle agent events (display and logging)."""
        # Logging is handled by the Emitter (if log_path is set)
        
        # Display
        if not settings.cli_show_events:
            return
        if self.ctx.thinking_mode:
            # Styled "Thinking..." block
            # formatted = format_event_cli(event) # "[Agent] {icon} {message}"
            icon = event.type  # e.g. "tool"
            # Map types to colors
            colors = {
                "tool": "cyan",
                "respond": "green",
                "retrieve": "blue",
                "scope": "magenta",
                "error": "red"
            }
            color = colors.get(event.type, "dim")
            
            # Use raw message for cleaner look if we customize
            # But format_event_cli handles icons. Let's reuse it but strip [Agent] prefix maybe?
            # format_event_cli returns "[Agent] {icon} {message}"
            
            text = format_event_cli(event).replace("[Agent] ", "")
            console.print(f"  [{color}]{text}[/{color}]")

    def cmd_pdf_text(self, args: list[str]):
        """Extract text from PDF. Usage: /pdf_text <path> [--pages 1-3]"""
        if not self._require_project(): return
        
        full_args = " ".join(args)
        pages = None
        if "--pages" in full_args:
            parts = full_args.split("--pages")
            path = parts[0].strip().strip('"\'')
            pages = parts[1].strip() if len(parts) > 1 else None
        else:
            path = full_args.strip().strip('"\'')

        
        if not path:
            console.print("[yellow]Usage: /pdf_text <path> [--pages 1-3][/yellow]")
            return
        
        from app.tools.pdf_utils import extract_text
        
        try:
            with self._loading("Extracting PDF text..."):
                result = extract_text(
                    path, 
                    self.ctx.project_dir, 
                    user_id=self.ctx.user_id, 
                    pages=pages
                )
            if "error" in result:
                console.print(f"[red]{result['error']}[/red]")
            else:
                console.print(f"[green]Text extracted![/green]")
                console.print(f"  Output: {result['text_path']}")
                console.print(f"  Pages: {result['page_count']} / {result['total_pages']}")
                console.print(f"  Characters: {result['chars_extracted']}")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

    # --- Query Handling ---

    def _handle_query(self, text: str):
        if not self._require_project(): return
        
        if not self.ctx.conversation_id:
             # Auto-create a chat if none active
             if settings.cli_verbose:
                 console.print("[dim]No active chat. Creating new 'Untitled Chat'...[/dim]")
             self.cmd_new("Untitled Chat")
        
        # Inject attachments
        if self.ctx.pending_attachments:
            for att in self.ctx.pending_attachments:
                text += f"\n[ATTACHMENT: {att}]"
            self.ctx.pending_attachments = []

        logger.info(f"Processing query: {text[:50]}...")
        
        try:
            # Initialize Pipeline
            # Logging: Persist reasoning to project chat logs
            log_path = os.path.join(self.ctx.project_dir, "reasoning_logs", f"{self.ctx.conversation_id}.jsonl")
            get_emitter().set_log_path(log_path)

            # Use db path for concurrent safe MemoryStore
            db_path = os.path.join(self.ctx.project_dir, "project.sqlite3")
            store = MemoryStore(db_path)
            
            # Use path for Preferences too? PreferencesManager uses direct file I/O or DB?
            # It uses JSON file, so it's fine.
            prefs = PreferencesManager(self.ctx.project_dir)
            
            rag = ProjectRAG(self.ctx.project_dir, settings.openai_api_key)
            # Global knowledge is loaded at startup, no per-chat sync needed
            
            # Build Graph
            from app.llms import build_llms
            llms = build_llms(settings)
            om = OrganicMemory(self.ctx.project_dir, settings.openai_api_key, store)
            
            graph = build_graph(
                llms, store, rag, prefs,
                settings.recent_turns,
                settings.summary_trigger_chars,
                self.ctx.project_dir,
                organic_memory=om,
                global_rag=self._global_rag  # Use singleton initialized at startup
            )
            
            # Execute
            state_path = os.path.join(self.ctx.project_dir, "chats", f"{self.ctx.conversation_id}_state.json")
            
            # Load existing state or init new
            state = {
                "conversation_id": self.ctx.conversation_id,
                "user_input": text,
                "messages": [], 
                "retrieved_docs": "",
                "summary": "",
                "recent": [],
                "answer": "",
                "user_id": self.ctx.user_id,
                "user_tier": self.ctx.tier.value,
                "project_dir": self.ctx.project_dir,  # Needed for MemoryResolver and usage accounting
                # Default flags
                "execution_mode": "COLLECTING",
                "approval_required": False,
                "plan": {},
                "skip_nodes": [],
                "research_done": False,
                "research_attempts": 0
            }
            
            if os.path.exists(state_path):
                try:
                    with open(state_path, "r", encoding="utf-8") as f:
                        saved = json.load(f)
                        # Merge saved status into state (keep fresh user_input)
                        state.update(saved)
                        state["user_input"] = text  # Always update input
                        
                        # Handle specific overrides
                        if text.lower().strip() == "confirm":
                            if state.get("approval_required"):
                                state["approval_required"] = False
                                state["execution_mode"] = "EXECUTE"
                                state["awaiting_user"] = False
                                if settings.cli_verbose:
                                    console.print("[green]Plan confirmed. Proceeding to execution...[/green]")
                            else:
                                if settings.cli_verbose:
                                    console.print("[yellow]Nothing to confirm.[/yellow]")

                        elif text.lower().strip() == "stop":
                            # Reset execution state
                            state["execution_mode"] = "COLLECTING"
                            state["approval_required"] = False
                            state["plan"] = {}
                            if settings.cli_verbose:
                                console.print("[red]Execution stopped. Resetting to collecting mode.[/red]")
                except Exception as e:
                    logger.error(f"Failed to load state: {e}")
            
            import asyncio
            with self._loading("Processing..."):
                out = asyncio.run(graph.ainvoke(state, config={"recursion_limit": 100}))
            
            # Persist State (excluding heavy objects if any, but our state is simple dicts/strings)
            # Filter out non-serializable if needed (messages might be objects? No, TypedDict but LangGraph output dict uses objects?)
            # Wait, LangGraph 'messages' are objects. We shouldn't persist them in JSON if they are complex.
            # But we rely on MemoryStore for messages.
            # So we can strip 'messages' from the JSON state we save.
            
            save_state = out.copy()
            if "messages" in save_state:
                del save_state["messages"] # Don't duplicate message storage
            
            try:
                os.makedirs(os.path.dirname(state_path), exist_ok=True)
                with open(state_path, "w", encoding="utf-8") as f:
                    json.dump(save_state, f, indent=2, default=str)
            except Exception as e:
                logger.error(f"Failed to save state: {e}")

            from app.response_schema import parse_json_safe
            raw_answer = out.get("answer", "")
            payload = parse_json_safe(raw_answer)
            if isinstance(payload, dict):
                text = payload.get("text", "") or ""
                follow_ups = payload.get("follow_ups", []) or []
                if follow_ups:
                    text = "\n".join([text] + [str(q) for q in follow_ups if q])
                console.print(text)
            else:
                console.print(raw_answer)
            
        except Exception as e:
            logger.error(f"Query error: {e}", exc_info=True)
            console.print(f"Error: {e}")

    # --- Helpers ---

    def _require_project(self) -> bool:
        # We now support detached chats via _default project, so strict requirement is relaxed
        # unless command purely makes sense only for USER projects.
        # But most commands (ingest, memory) work on the *active* project/default.
        if not self.ctx.project_dir:
             self.ctx.set_project(DEFAULT_PROJECT_NAME)
        return True

    def _get_organic_memory(self) -> OrganicMemory:
        if not self.ctx.project_dir: return None
        db_path = os.path.join(self.ctx.project_dir, "project.sqlite3")
        return OrganicMemory(self.ctx.project_dir, settings.openai_api_key, MemoryStore(db_path))

    def _sync_knowledge(self, rag: ProjectRAG, store: MemoryStore):
        """Sync global knowledge files if changed."""
        if getattr(rag, "_synced", False): return
        
        k_dir = settings.knowledge_dir
        if not os.path.exists(k_dir): return
        
        # Quick fingerprint check
        file_states = []
        for root, _, files in os.walk(k_dir):
            for f in files:
                if f.lower().endswith((".pdf", ".txt", ".md")):
                    p = os.path.join(root, f)
                    file_states.append(f"{f}:{os.path.getmtime(p)}")
        
        current_fp = hashlib.md5(",".join(sorted(file_states)).encode()).hexdigest()
        stored_fp = store.get_metadata("knowledge_fingerprint")
        
        # Check if FAISS index actually exists on disk
        index_exists = os.path.exists(rag.index_dir)
        
        if current_fp != stored_fp or not index_exists:
            count = 0
            with self._loading("Syncing knowledge..."):
                for root, _, files in os.walk(k_dir):
                     for f in files:
                        if f.lower().endswith((".pdf", ".txt", ".md")):
                            try:
                                path = os.path.join(root, f)
                                content = ""
                                if f.endswith(".pdf"):
                                    from pypdf import PdfReader
                                    content = "\n".join([p.extract_text() for p in PdfReader(path).pages])
                                else:
                                    with open(path, "r", encoding="utf-8") as file:
                                        content = file.read()
                                
                                if content.strip():
                                    rag.ingest_texts([content], source=f"global:{f}")
                                    count += 1
                            except Exception as e:
                                logger.error(f"Sync failed for {f}: {e}")
            
            store.set_metadata("knowledge_fingerprint", current_fp)
            if count: console.print(f"[green]Synced {count} files.[/green]")
            
        rag._synced = True


def main():
    agent = CLIAgent()
    agent.start()

if __name__ == "__main__":
    main()
