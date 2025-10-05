# Graph RAG System Backend

A simplified cloud-based Graph RAG (Retrieval-Augmented Generation) system using Neo4j Aura and Pinecone.

## Architecture

- **Neo4j Aura**: Cloud graph database for all data storage (users, documents, knowledge graph)
- **Pinecone**: Cloud vector database for semantic search
- **FastAPI**: Modern Python web framework
- **No Docker Required**: Runs directly with Python

## Setup

### Prerequisites

- Python 3.12+ (Note: Python 3.13 may have compatibility issues with some ML packages)
- Neo4j Aura account
- Pinecone account

### Installation

1. Create a virtual environment:
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Copy `.env.template` to `.env` and configure your cloud services:
```bash
cp .env.template .env
```

### Configuration

Update `.env` with your credentials:

```env
# Neo4j Aura
NEO4J_URI=neo4j+s://your-instance.databases.neo4j.io
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-password
NEO4J_DATABASE=neo4j

# Pinecone
PINECONE_API_KEY=your-pinecone-api-key

# Other settings...
```

## Running

Start the backend server:
```bash
python app.py
```

The API will be available at:
- http://localhost:8000 - API root
- http://localhost:8000/docs - Interactive API documentation
- http://localhost:8000/redoc - Alternative API documentation

## API Endpoints

- `/api/v1/auth/` - Authentication (register, login, user management)
- `/api/v1/documents/` - Document upload and processing
- `/api/v1/graph/` - Knowledge graph operations
- `/api/v1/query/` - RAG query interface
- `/api/v1/environments/` - Environment configuration

## Development

### Code Style

```bash
black .
isort .
mypy .
```

### Testing

```bash
pytest
```

## Deployment

This backend is ready for deployment to any cloud platform:
- Heroku
- AWS App Runner
- Google Cloud Run
- Azure App Service

No Docker or local databases required!