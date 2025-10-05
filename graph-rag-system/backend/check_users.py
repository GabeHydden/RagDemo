#!/usr/bin/env python
"""Check users in Neo4j database"""
import asyncio
import os
import sys
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Load environment variables
load_dotenv()

async def check_users():
    """Check all users in database"""
    from neo4j import AsyncGraphDatabase
    
    uri = os.getenv("NEO4J_URI")
    user = os.getenv("NEO4J_USER")
    password = os.getenv("NEO4J_PASSWORD")
    
    print(f"Connecting to: {uri}")
    driver = AsyncGraphDatabase.driver(uri, auth=(user, password))
    
    try:
        async with driver.session() as session:
            # Count users
            result = await session.run("MATCH (u:User) RETURN count(u) as count")
            record = await result.single()
            print(f"\nTotal users: {record['count']}")
            
            # List all users
            result = await session.run("MATCH (u:User) RETURN u ORDER BY u.created_at DESC LIMIT 10")
            
            print("\nRecent users:")
            async for record in result:
                user_data = record["u"]
                print(f"- Username: {user_data.get('username')}, Email: {user_data.get('email')}, Created: {user_data.get('created_at')}")
            
            # Clean up test users (optional)
            response = input("\nDo you want to delete all test users? (y/n): ")
            if response.lower() == 'y':
                result = await session.run("""
                    MATCH (u:User)
                    WHERE u.username STARTS WITH 'testuser_'
                    DELETE u
                    RETURN count(u) as deleted_count
                """)
                record = await result.single()
                print(f"Deleted {record['deleted_count']} test users")
                
    finally:
        await driver.close()

if __name__ == "__main__":
    asyncio.run(check_users())