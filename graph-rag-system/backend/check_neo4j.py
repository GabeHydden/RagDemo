#!/usr/bin/env python3
"""
Check Neo4j database state.
"""
import asyncio
from neo4j import AsyncGraphDatabase
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Neo4j connection details from .env
NEO4J_URI = "neo4j+s://f1a88652.databases.neo4j.io"
NEO4J_USER = "f1a88652"
NEO4J_PASSWORD = "BznBJa0lgfHENFFibH2lPsb_KRAbAkhglkz0zOmagn8"

async def check_database_state():
    """Check the current state of the Neo4j database."""
    
    driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    try:
        async with driver.session() as session:
            logger.info("Connected to Neo4j database")
            
            print("\n=== CURRENT DATABASE STATE ===\n")
            
            # Check node types
            result = await session.run("""
                MATCH (n)
                RETURN DISTINCT labels(n) as labels, count(n) as count
                ORDER BY count DESC
            """)
            
            print("Node types:")
            total_nodes = 0
            async for record in result:
                print(f"  {record['labels']}: {record['count']} nodes")
                total_nodes += record['count']
            print(f"  Total: {total_nodes} nodes\n")
            
            # Check relationship types
            result = await session.run("""
                MATCH ()-[r]->()
                RETURN DISTINCT type(r) as type, count(r) as count
                ORDER BY count DESC
            """)
            
            print("Relationship types:")
            total_relationships = 0
            async for record in result:
                print(f"  {record['type']}: {record['count']} relationships")
                total_relationships += record['count']
            if total_relationships == 0:
                print("  (No relationships found)")
            print(f"  Total: {total_relationships} relationships\n")
            
            # Check for any Document nodes
            result = await session.run("""
                MATCH (d:Document)
                RETURN count(d) as count, 
                       collect(DISTINCT d.status) as statuses
            """)
            
            doc_info = await result.single()
            if doc_info['count'] > 0:
                print(f"Documents: {doc_info['count']} documents")
                print(f"  Statuses: {', '.join(doc_info['statuses'])}\n")
            else:
                print("Documents: No documents found\n")
            
            # Check for any Environment nodes
            result = await session.run("""
                MATCH (e:Environment)
                RETURN count(e) as count,
                       collect(e.name) as names
            """)
            
            env_info = await result.single()
            if env_info['count'] > 0:
                print(f"Environments: {env_info['count']} environments")
                print(f"  Names: {', '.join(env_info['names'])}\n")
            else:
                print("Environments: No environments found\n")
                
            print("=== DATABASE CHECK COMPLETE ===")
            
            if total_nodes == 1:  # Only User node exists
                print("\n[SUCCESS] The database is clean and ready for the new LLM-based extraction system!")
            else:
                print("\n[WARNING] The database contains data that may need cleanup before using the new system.")
                
    except Exception as e:
        logger.error(f"Error checking database: {e}")
        raise
    finally:
        await driver.close()
        logger.info("Disconnected from Neo4j")

if __name__ == "__main__":
    asyncio.run(check_database_state())