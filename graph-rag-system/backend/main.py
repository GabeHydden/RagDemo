from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from typing import Optional, List
import structlog

try:
    from .config import settings
    from .api import auth, documents, environments, graph, query, admin, settings as settings_api
    from .api import archive, conversations
    from .services import GraphService
except ImportError:
    # Fallback for direct execution
    from config import settings
    from api import auth, documents, environments, graph, query, admin, settings as settings_api
    try:
        from api import archive
    except ImportError:
        archive = None
    try:
        from api import conversations
    except ImportError:
        conversations = None
    from services import GraphService


logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting Graph RAG System", version=settings.api_version)
    
    # Initialize Neo4J database connection
    try:
        from .core.database import init_db, db
    except ImportError:
        from core.database import init_db, db
    
    await init_db()
    
    # Initialize graph database indexes
    graph_service = GraphService()
    await graph_service.create_indexes()
    
    yield
    
    # Shutdown
    await graph_service.close()
    await db.close()
    logger.info("Shutting down Graph RAG System")


app = FastAPI(
    title=settings.app_name,
    version=settings.api_version,
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix=f"/api/{settings.api_version}/auth", tags=["auth"])
app.include_router(documents.router, prefix=f"/api/{settings.api_version}/documents", tags=["documents"])
app.include_router(environments.router, prefix=f"/api/{settings.api_version}/environments", tags=["environments"])
app.include_router(graph.router, prefix=f"/api/{settings.api_version}/graph", tags=["graph"])
app.include_router(query.router, prefix=f"/api/{settings.api_version}/query", tags=["query"])
app.include_router(admin.router, prefix=f"/api/{settings.api_version}/admin", tags=["admin"])
app.include_router(archive.router, prefix=f"/api/{settings.api_version}/archive", tags=["archive"])
app.include_router(settings_api.router, prefix=f"/api/{settings.api_version}/settings", tags=["settings"])
app.include_router(conversations.router, prefix=f"/api/{settings.api_version}/conversations", tags=["conversations"])


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": settings.api_version,
        "status": "operational"
    }


@app.get("/health")
async def health_check():
    # Check critical services
    checks = {
        "api": "healthy",
        "neo4j": "unknown",
        "storage": "unknown",
        "vector_db": "unknown"
    }
    
    try:
        # Check Neo4j
        graph_service = GraphService()
        # Simple query to check connection
        async with graph_service.driver.session() as session:
            await session.run("RETURN 1")
        checks["neo4j"] = "healthy"
    except Exception as e:
        checks["neo4j"] = f"unhealthy: {str(e)}"
    
    # Overall status
    all_healthy = all(v == "healthy" or v == "unknown" for v in checks.values())
    
    return {
        "status": "healthy" if all_healthy else "degraded",
        "checks": checks
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        workers=settings.workers if not settings.debug else 1
    )