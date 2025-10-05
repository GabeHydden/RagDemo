#!/usr/bin/env python
"""
Entry point for the Graph RAG System backend.
This file handles the import paths correctly when running from the backend directory.
"""
import sys
import os

# Add the parent directory to the Python path so we can import as a package
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Now import from backend as a package
from backend.main import app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)