#!/usr/bin/env python
"""Quick test script to verify backend configuration"""

import os
import sys
from pathlib import Path

# Add backend to Python path
backend_path = Path(__file__).parent / "backend"
sys.path.insert(0, str(backend_path))

def test_imports():
    """Test that all imports work"""
    print("Testing imports...")
    try:
        from config import settings
        print("✓ Config loaded")
        
        from models import Document, GraphNode, Environment
        print("✓ Models imported")
        
        from services import DocumentService, GraphService
        print("✓ Services imported")
        
        print("\nSettings:")
        print(f"  App Name: {settings.app_name}")
        print(f"  API Version: {settings.api_version}")
        print(f"  Neo4j URI: {settings.neo4j_uri}")
        print(f"  Storage Backend: {settings.storage_backend}")
        
        return True
    except Exception as e:
        print(f"✗ Import error: {e}")
        return False

def test_neo4j_connection():
    """Test Neo4j connection"""
    print("\nTesting Neo4j connection...")
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(
            "bolt://localhost:7687",
            auth=("neo4j", "password123")
        )
        with driver.session() as session:
            result = session.run("RETURN 1 as test")
            record = result.single()
            if record["test"] == 1:
                print("✓ Neo4j connected successfully")
                return True
    except Exception as e:
        print(f"✗ Neo4j connection failed: {e}")
        return False

def main():
    print("Graph RAG System Backend Test\n")
    
    # Check .env file
    if not Path(".env").exists():
        print("⚠️  Warning: .env file not found")
        print("  Creating from template...")
        import shutil
        shutil.copy(".env.example", ".env")
        print("  Please edit .env with your configuration\n")
    
    # Run tests
    tests_passed = 0
    tests_total = 2
    
    if test_imports():
        tests_passed += 1
    
    if test_neo4j_connection():
        tests_passed += 1
    
    print(f"\n{tests_passed}/{tests_total} tests passed")
    
    if tests_passed == tests_total:
        print("\n✅ Backend is ready to run!")
        print("\nTo start the backend server:")
        print("  cd backend")
        print("  python -m venv venv")
        print("  # Activate venv")
        print("  pip install -r requirements.txt")
        print("  uvicorn main:app --reload")
    else:
        print("\n❌ Some tests failed. Please check the configuration.")

if __name__ == "__main__":
    main()