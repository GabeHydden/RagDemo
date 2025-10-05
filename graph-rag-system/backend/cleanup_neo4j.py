#!/usr/bin/env python3
"""
Clean up Neo4j database entities from the old parsing methodology.
This script will remove old entity types and relationships that are no longer
applicable with the new LLM-based extraction system.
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

async def cleanup_old_entities():
    """Clean up entities from the old parsing methodology."""
    
    driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    try:
        async with driver.session() as session:
            logger.info("Connected to Neo4j database")
            
            # First, let's see what types of nodes and relationships exist
            logger.info("Checking existing node types...")
            result = await session.run("""
                MATCH (n)
                RETURN DISTINCT labels(n) as labels, count(n) as count
                ORDER BY count DESC
            """)
            
            print("\nExisting node types:")
            async for record in result:
                print(f"  {record['labels']}: {record['count']} nodes")
            
            # Check relationship types
            logger.info("Checking existing relationship types...")
            result = await session.run("""
                MATCH ()-[r]->()
                RETURN DISTINCT type(r) as type, count(r) as count
                ORDER BY count DESC
            """)
            
            print("\nExisting relationship types:")
            async for record in result:
                print(f"  {record['type']}: {record['count']} relationships")
            
            # Now let's clean up old extraction data
            # We'll keep User, Environment, Document nodes but remove all extraction-based nodes
            
            print("\nCleaning up old extraction data...")
            
            # Delete all Node entities (these are from the old extraction)
            logger.info("Deleting old extraction nodes...")
            result = await session.run("""
                MATCH (n:Node)
                RETURN count(n) as total, 
                       sum(CASE WHEN n.node_type = 'entity' THEN 1 ELSE 0 END) as entities,
                       sum(CASE WHEN n.node_type = 'concept' THEN 1 ELSE 0 END) as concepts,
                       sum(CASE WHEN n.node_type = 'chunk' THEN 1 ELSE 0 END) as chunks,
                       sum(CASE WHEN n.node_type = 'document' THEN 1 ELSE 0 END) as documents
            """)
            
            stats = await result.single()
            print(f"\nFound {stats['total']} extraction nodes to delete:")
            print(f"  - Entities: {stats['entities']}")
            print(f"  - Concepts: {stats['concepts']}")
            print(f"  - Chunks: {stats['chunks']}")
            print(f"  - Document nodes: {stats['documents']}")
            
            # Delete all EDGE relationships
            logger.info("Deleting old extraction relationships...")
            result = await session.run("""
                MATCH ()-[r:EDGE]->()
                RETURN count(r) as count
            """)
            edge_count = (await result.single())['count']
            print(f"\nFound {edge_count} EDGE relationships to delete")
            
            # Ask for confirmation
            confirm = input("\nDo you want to proceed with deletion? (yes/no): ")
            if confirm.lower() != 'yes':
                print("Cleanup cancelled.")
                return
            
            # Perform the deletion
            logger.info("Deleting extraction nodes and relationships...")
            
            # Delete all EDGE relationships
            result = await session.run("""
                MATCH ()-[r:EDGE]->()
                DELETE r
                RETURN count(r) as deleted
            """)
            deleted = (await result.single())['deleted']
            print(f"Deleted {deleted} EDGE relationships")
            
            # Delete all Node entities
            result = await session.run("""
                MATCH (n:Node)
                DETACH DELETE n
                RETURN count(n) as deleted
            """)
            deleted = (await result.single())['deleted']
            print(f"Deleted {deleted} Node entities")
            
            # Delete any orphaned chunks that might exist
            result = await session.run("""
                MATCH (c:Chunk)
                DETACH DELETE c
                RETURN count(c) as deleted
            """)
            deleted = (await result.single())['deleted']
            print(f"Deleted {deleted} Chunk entities")
            
            # Reset document processing status
            logger.info("Resetting document processing status...")
            result = await session.run("""
                MATCH (d:Document)
                WHERE d.status IN ['processed', 'processing']
                SET d.status = 'pending',
                    d.chunks_created = 0,
                    d.nodes_created = 0,
                    d.edges_created = 0,
                    d.processing_progress = null
                RETURN count(d) as reset
            """)
            reset_count = (await result.single())['reset']
            print(f"\nReset {reset_count} documents to pending status")
            
            # Final verification
            print("\nVerifying cleanup...")
            result = await session.run("""
                MATCH (n)
                WHERE any(label in labels(n) WHERE label IN ['Node', 'Chunk'])
                RETURN count(n) as remaining
            """)
            remaining = (await result.single())['remaining']
            
            if remaining == 0:
                print("✅ Cleanup successful! All old extraction data has been removed.")
                print("\nRemaining entities:")
                
                result = await session.run("""
                    MATCH (n)
                    RETURN DISTINCT labels(n) as labels, count(n) as count
                    ORDER BY count DESC
                """)
                
                async for record in result:
                    print(f"  {record['labels']}: {record['count']} nodes")
            else:
                print(f"⚠️  Warning: {remaining} extraction nodes still remain")
                
    except Exception as e:
        logger.error(f"Error during cleanup: {e}")
        raise
    finally:
        await driver.close()
        logger.info("Disconnected from Neo4j")

if __name__ == "__main__":
    asyncio.run(cleanup_old_entities())