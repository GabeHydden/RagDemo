from neo4j import AsyncGraphDatabase, AsyncDriver
from typing import AsyncGenerator
import logging

from ..config import settings

logger = logging.getLogger(__name__)


class Neo4JDatabase:
    """Neo4J database connection manager"""
    
    def __init__(self):
        self.driver: AsyncDriver = None
        self.database = settings.neo4j_database
    
    async def connect(self):
        """Initialize Neo4J connection"""
        if not self.driver:
            self.driver = AsyncGraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password)
            )
            # Create necessary indexes
            await self.create_indexes()
    
    async def close(self):
        """Close Neo4J connection"""
        if self.driver:
            await self.driver.close()
    
    async def create_indexes(self):
        """Create indexes for optimal performance"""
        # For Neo4j Aura, we might not need to specify database
        async with self.driver.session() as session:
            queries = [
                # User indexes
                "CREATE INDEX user_id IF NOT EXISTS FOR (u:User) ON (u.id)",
                "CREATE INDEX user_email IF NOT EXISTS FOR (u:User) ON (u.email)",
                "CREATE INDEX user_username IF NOT EXISTS FOR (u:User) ON (u.username)",
                # Node indexes
                "CREATE INDEX node_id IF NOT EXISTS FOR (n:Node) ON (n.id)",
                "CREATE INDEX node_env IF NOT EXISTS FOR (n:Node) ON (n.environment_id)",
                "CREATE INDEX node_type IF NOT EXISTS FOR (n:Node) ON (n.node_type)",
                # Edge indexes
                "CREATE INDEX edge_id IF NOT EXISTS FOR ()-[r:EDGE]-() ON (r.id)",
                "CREATE INDEX edge_env IF NOT EXISTS FOR ()-[r:EDGE]-() ON (r.environment_id)",
                # Full text indexes
                "CREATE FULLTEXT INDEX node_label IF NOT EXISTS FOR (n:Node) ON EACH [n.label]",
            ]
            
            for query in queries:
                try:
                    await session.run(query)
                    logger.info(f"Created index: {query}")
                except Exception as e:
                    # Index might already exist
                    logger.debug(f"Index creation skipped: {e}")
    
    def session(self, **kwargs):
        """Get a Neo4J session"""
        # Don't specify database for Neo4j Aura - it uses the default
        return self.driver.session(**kwargs)


# Global database instance
db = Neo4JDatabase()


async def get_db() -> AsyncGenerator:
    """Dependency for getting database session"""
    async with db.session() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db():
    """Initialize database connection and indexes"""
    await db.connect()
    logger.info("Neo4J database initialized")