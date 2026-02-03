"""
Singleton file logger for the CLI agent.
Provides a single logger instance that writes to both console and file.
"""
from __future__ import annotations
import logging
import os
from pathlib import Path
from typing import Optional


class SingletonLogger:
    """
    Singleton logger that ensures only one logger instance exists.
    Logs are written to both console (INFO+) and file (DEBUG+).
    """
    _instance: Optional['SingletonLogger'] = None
    _logger: Optional[logging.Logger] = None
    _initialized: bool = False

    def __new__(cls) -> 'SingletonLogger':
        """
        Ensure only one SingletonLogger instance exists (singleton pattern).
        
        This method overrides the default object creation. It checks if an instance
        already exists in the class variable _instance. If not, it creates a new one
        and stores it. Subsequent calls return the same instance, ensuring only one
        logger exists throughout the application lifecycle.
        
        The singleton pattern is used here to prevent multiple loggers from being
        created, which would cause duplicate log messages and waste resources.
        
        Returns:
            SingletonLogger: The single instance of SingletonLogger (creates if needed)
        
        Example:
            >>> logger1 = SingletonLogger()
            >>> logger2 = SingletonLogger()
            >>> logger1 is logger2  # True - same instance
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """
        Initialize the logger if not already initialized.
        
        This method checks the _initialized class variable to prevent re-initialization.
        On first call, it sets up the logger configuration. Subsequent calls do nothing,
        ensuring the logger is only configured once even if __init__ is called multiple
        times (which can happen with singletons).
        
        The initialization flag is stored as a class variable, not instance variable,
        so it persists across all instances (though there should only be one).
        
        Side Effects:
            - Calls _setup_logger() on first call
            - Sets _initialized class variable to True
        """
        if not self._initialized:
            self._setup_logger()
            SingletonLogger._initialized = True

    def _setup_logger(self) -> None:
        """
        Configure the logger with file and console handlers.
        
        This method sets up the Python logging system with two handlers:
        1. File handler: Writes all DEBUG+ logs to logs/cli_agent.log
        2. Console handler: Writes INFO+ logs to stdout/stderr
        
        The file handler uses a detailed format with timestamps, logger name, level,
        filename, line number, and message. The console handler uses a simpler format
        with just level and message for readability.
        
        The method checks if handlers already exist to prevent duplicate handlers,
        which would cause log messages to appear multiple times.
        
        The logs directory is created automatically if it doesn't exist. The log file
        uses UTF-8 encoding to support international characters.
        
        Side Effects:
            - Creates 'logs/' directory if it doesn't exist
            - Creates or appends to 'logs/cli_agent.log' file
            - Configures Python logging system
            - Adds handlers to the logger
            - Logs initialization message
        
        Raises:
            OSError: If directory or file creation fails (permissions, disk full, etc.)
        """
        # Create logs directory if it doesn't exist
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        
        # Log file path
        log_file = log_dir / "cli_agent.log"
        
        # Create logger
        self._logger = logging.getLogger("cli_agent")
        self._logger.setLevel(logging.DEBUG)
        
        # Prevent duplicate handlers if logger already exists
        if self._logger.handlers:
            return
        
        # File handler - logs everything (DEBUG+)
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        
        # Console handler - logs INFO and above
        log_to_console = os.getenv("LOG_TO_CONSOLE", "false").lower() == "true"
        console_handler = None
        if log_to_console:
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            console_formatter = logging.Formatter(
                '%(levelname)s - %(message)s'
            )
            console_handler.setFormatter(console_formatter)
        
        # Add handlers
        self._logger.addHandler(file_handler)
        if console_handler:
            self._logger.addHandler(console_handler)
        
        # Log initialization
        self._logger.info(f"Logger initialized. Log file: {log_file.absolute()}")

    def get_logger(self) -> logging.Logger:
        """
        Get the configured Python logger instance.
        
        This method returns the logging.Logger instance that was configured in
        _setup_logger(). If for some reason the logger hasn't been set up yet
        (shouldn't happen in normal flow), it calls _setup_logger() first.
        
        The returned logger can be used with standard Python logging methods:
        - logger.debug("message")
        - logger.info("message")
        - logger.warning("message")
        - logger.error("message")
        - logger.exception("message")  # Includes stack trace
        
        Returns:
            logging.Logger: The configured logger instance with file and console
                          handlers attached. Ready to use for logging throughout
                          the application.
        
        Example:
            >>> logger = SingletonLogger().get_logger()
            >>> logger.info("Application started")
            # Logs to both file and console
        """
        if self._logger is None:
            self._setup_logger()
        return self._logger


# Global function to get the logger instance
def get_logger() -> logging.Logger:
    """
    Convenience function to get the singleton logger instance.
    
    This is the recommended way to get a logger throughout the application.
    It creates a SingletonLogger instance (or returns existing one) and gets
    its logger. This provides a simple, consistent API for logging.
    
    Usage pattern:
        from app.logger import get_logger
        logger = get_logger()
        logger.info("Something happened")
    
    The function ensures:
    - Only one logger instance exists (singleton)
    - Logger is properly configured with handlers
    - Same logger is returned on every call
    
    Returns:
        logging.Logger: The configured logger instance ready for use.
                      Has both file handler (DEBUG+) and console handler (INFO+).
    
    Example:
        >>> logger = get_logger()
        >>> logger.debug("Debug message")  # File only
        >>> logger.info("Info message")     # File + console
        >>> logger.error("Error message")   # File + console
    """
    return SingletonLogger().get_logger()


# Per-thread logging support
_thread_handler: Optional[logging.FileHandler] = None


def attach_thread_logger(thread_log_path: str) -> None:
    """
    Attach a per-thread file handler to the global logger.
    
    Args:
        thread_log_path: Absolute path to the thread's runtime.log file.
    
    Side Effects:
        - Removes any existing thread handler
        - Creates parent directories if needed
        - Adds new file handler to the logger
    """
    global _thread_handler
    logger_instance = get_logger()
    
    # Remove previous thread handler if exists
    detach_thread_logger()
    
    # Create directory if needed
    os.makedirs(os.path.dirname(thread_log_path), exist_ok=True)
    
    # Create new handler
    _thread_handler = logging.FileHandler(thread_log_path, encoding='utf-8')
    _thread_handler.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    _thread_handler.setFormatter(formatter)
    
    # Attach to logger
    logger_instance.addHandler(_thread_handler)
    logger_instance.debug(f"Attached thread logger: {thread_log_path}")


def detach_thread_logger() -> None:
    """
    Remove the per-thread file handler from the global logger.
    
    Safe to call even if no thread handler is attached.
    """
    global _thread_handler
    if _thread_handler is not None:
        logger_instance = get_logger()
        logger_instance.removeHandler(_thread_handler)
        _thread_handler.close()
        _thread_handler = None

