"""
Tools module - defines tools that the agent can call.
Includes calculator and RAG search tools.
"""
from __future__ import annotations
from typing import Dict, Any
from langchain_core.tools import tool
from app.rag import ProjectRAG
from app.logger import get_logger

# Initialize logger
logger = get_logger()


@tool
def calc(expression: str) -> str:
    """
    Evaluate a simple mathematical expression safely using Python's eval().
    
    This tool allows the LLM to perform basic arithmetic calculations. It uses
    a whitelist approach to security: only allows specific characters (digits,
    operators, parentheses, spaces, decimal point, percent). This prevents code
    injection attacks while allowing legitimate math expressions.
    
    The eval() is executed in a restricted environment with no builtins, preventing
    access to Python functions like open(), __import__(), etc. This makes it safe
    for evaluating simple math expressions but not arbitrary Python code.
    
    Supported operations: addition (+), subtraction (-), multiplication (*),
    division (/), parentheses for grouping, decimal numbers, percentages (%).
    
    Args:
        expression: A mathematical expression as a string.
                   Examples:
                   - "2 + 2"
                   - "10 * (3 + 4)"
                   - "100 / 4"
                   - "3.14 * 2"
        
    Returns:
        str: The result of the calculation as a string, or an error message if:
            - Expression contains disallowed characters
            - Expression is syntactically invalid
            - Division by zero or other math error occurs
            Examples: "4", "70", "Error: division by zero"
    
    Security Note:
        This function uses eval() which can be dangerous. The whitelist approach
        mitigates risk, but be cautious with untrusted input. For production,
        consider using a proper math expression parser library.
    
    Example:
        >>> calc("2 + 2")
        "4"
        >>> calc("10 * (3 + 4)")
        "70"
        >>> calc("import os")  # Rejected
        "Rejected: contains unsupported characters."
    """
    logger.debug(f"Calculator tool called with expression: {expression}")
    
    import ast
    import operator

    logger.debug(f"Calculator tool called with expression: {expression}")
    
    # Safe operators mapping
    operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
        ast.Mod: operator.mod,
        ast.USub: operator.neg,
    }

    def eval_node(node):
        if isinstance(node, ast.Constant):  # Number (literal)
            return node.value
        elif isinstance(node, ast.BinOp):  # <left> <op> <right>
            op_type = type(node.op)
            if op_type in operators:
                left = eval_node(node.left)
                right = eval_node(node.right)
                if op_type is ast.Pow:
                    # Bound exponentiation to prevent CPU/memory abuse
                    if not isinstance(right, (int, float)) or abs(right) > 6:
                        raise ValueError("Exponent too large")
                    if not isinstance(left, (int, float)) or abs(left) > 1_000_000:
                        raise ValueError("Base too large")
                return operators[op_type](left, right)
        elif isinstance(node, ast.UnaryOp): # - <operand>
            op_type = type(node.op)
            if op_type in operators:
                return operators[op_type](eval_node(node.operand))
        
        raise SyntaxError(f"Unsupported operation: {node}")

    try:
        # Check length to prevent DOS (e.g. 10**100000)
        if len(expression) > 100:
             return "Error: Expression too long"
             
        # Parse into AST
        tree = ast.parse(expression, mode='eval')
        
        # safely evaluate
        result = eval_node(tree.body)
        
        logger.info(f"Calculator result: {expression} = {result}")
        return str(result)
        
    except ZeroDivisionError:
        logger.warning(f"Calculator division by zero: {expression}")
        return "Error: Division by zero"
    except (SyntaxError, ValueError, TypeError) as e:
        logger.warning(f"Calculator syntax/value error: {expression} -> {e}")
        return f"Error: Invalid expression ({str(e)})"
    except Exception as e:
        logger.error(f"Calculator unexpected error: {e}", exc_info=True)
        return f"Error: {str(e)}"


def make_rag_search_tool(rag: ProjectRAG):
    """
    Factory function that creates a RAG search tool bound to a specific project.
    
    This is a higher-order function that takes a ProjectRAG instance and returns
    a LangChain tool function. The returned tool is bound to that specific RAG
    instance's search method, allowing the LLM to search the project's knowledge
    base during conversation.
    
    The tool is created using LangChain's @tool decorator, which makes it callable
    by the LLM when it decides tool usage is appropriate. The LLM can invoke this
    tool to retrieve relevant context from the project's documents.
    
    Each project gets its own RAG search tool instance, ensuring that searches
    are scoped to the correct project's knowledge base.
    
    Args:
        rag: A ProjectRAG instance that has been initialized for a specific project.
            This instance's search() method will be called when the tool is invoked.
            The RAG instance should already have documents ingested (or can work
            with an empty index).
    
    Returns:
        A LangChain Tool object that can be:
        - Added to the LLM's tool list via bind_tools()
        - Called by the LLM during conversation
        - Invoked manually with .run_sync({"query": "..."})
        
        The tool function signature is: search_project_docs(query: str) -> str
    
    Example:
        >>> rag = ProjectRAG("data/projects/myproj", api_key)
        >>> search_tool = make_rag_search_tool(rag)
        >>> # search_tool can now be added to LLM tools
        >>> result = search_tool.run_sync({"query": "Python decorators"})
    """
    @tool
    def search_project_docs(query: str) -> str:
        """
        Search the current project's knowledge base and return formatted results.
        
        This tool function is called by the LLM when it needs to retrieve information
        from the project's RAG index. It performs a semantic search, finds the top
        matching documents, and formats them as a readable string that the LLM can
        incorporate into its response.
        
        The function:
        1. Calls rag.search() to find top-k similar documents (k=4)
        2. Formats each result with its source and a content preview (800 chars)
        3. Returns a formatted string with numbered results
        4. Returns "No matches." if no documents found
        
        The formatted output helps the LLM cite sources in its responses (e.g., "According
        to snippet [1]..."). The 800-character preview provides enough context without
        overwhelming the token budget.
        
        Args:
            query: The search query string. This is what the LLM wants to find
                  information about. Examples: "Python async", "API documentation",
                  "deployment process"
        
        Returns:
            str: A formatted string containing search results, or "No matches." if
                nothing found. Format:
                "[1] source=<source_name>\n<content_preview>\n\n[2] source=...\n..."
                
                Each result is numbered and includes the source metadata and a preview
                of the document content (truncated to 800 characters).
        
        Raises:
            Exception: If RAG search fails, returns error message string instead of raising
        
        Example:
            >>> tool = make_rag_search_tool(rag_instance)
            >>> result = tool.run_sync({"query": "Python decorators"})
            >>> # Returns: "[1] source=cli\nPython decorators are functions..."
        """
        logger.debug(f"RAG search tool called with query: '{query[:50]}...'")
        
        try:
            docs = rag.search(query, k=4)
            logger.debug(f"RAG search returned {len(docs)} documents")
            
            if not docs:
                logger.debug("No matches found in RAG search")
                return "No matches."
            
            # Format results
            out = []
            for i, d in enumerate(docs, 1):
                src = d.metadata.get("source", "unknown")
                content_preview = d.page_content[:800]
                out.append(f"[{i}] source={src}\n{content_preview}")
                logger.debug(f"Result {i}: source={src}, len={len(d.page_content)}")
            
            result = "\n\n".join(out)
            logger.info(f"RAG search completed, returning {len(docs)} results")
            return result
        except Exception as e:
            logger.error(f"RAG search tool error: {e}", exc_info=True)
            return f"Error searching documents: {e}"
    
    return search_project_docs
