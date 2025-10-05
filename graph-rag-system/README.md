# Graph RAG System

A cloud-hosted Graph RAG (Retrieval-Augmented Generation) system that combines document management, knowledge graph construction, and intelligent retrieval with customizable AI responses.

## Features

- **Document Management**: Upload and process multiple document formats (PDF, DOCX, TXT, MD, HTML)
- **Knowledge Graph**: Automatic extraction of entities, concepts, and relationships using Neo4j
- **Sandboxed Environments**: Multiple isolated environments with distinct settings
- **Graph-Enhanced Retrieval**: Combines vector search with graph traversal for better context
- **Customizable AI Responses**: Adjustable adherence levels and personality settings
- **Cloud-Native Architecture**: Scalable deployment on AWS/GCP/Azure

## Architecture

### Backend Stack
- **FastAPI**: High-performance REST API
- **Neo4j**: Graph database for knowledge representation
- **PostgreSQL**: Relational database for metadata
- **Redis**: Caching and job queue
- **Celery**: Distributed task processing
- **Docker**: Containerization

### Frontend Stack
- **React 18**: Modern UI framework
- **TypeScript**: Type-safe development
- **Material-UI**: Component library
- **Cytoscape.js**: Graph visualization
- **React Query**: Data fetching and caching

### AI/ML Stack
- **spaCy**: NLP and entity recognition
- **Transformers**: Advanced NER models
- **Sentence Transformers**: Document embeddings
- **LangChain**: LLM orchestration
- **OpenAI/Anthropic**: LLM providers

## Quick Start

### Prerequisites
- Docker and Docker Compose
- Python 3.11+
- Node.js 18+
- Neo4j 5.x
- PostgreSQL 16+

### Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd graph-rag-system
```

2. Copy environment variables:
```bash
cp .env.example .env
# Edit .env with your API keys and settings
```

3. Start services with Docker Compose:
```bash
docker-compose up -d
```

4. Initialize the database:
```bash
docker-compose exec backend python -m alembic upgrade head
```

5. Access the application:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- Neo4j Browser: http://localhost:7474
- Flower (Celery monitoring): http://localhost:5555

## Environment Configuration

Environments can be configured with different settings:

```json
{
  "adherence_level": 0.9,  // 0=creative, 1=strict
  "inference_allowed": true,
  "personality": {
    "tone": "professional",
    "formality": 0.8,
    "verbosity": 0.5,
    "use_examples": true,
    "use_analogies": false
  },
  "response_constraints": {
    "citation_required": true,
    "confidence_threshold": 0.8,
    "max_length": 500
  }
}
```

### Example Environments

1. **Medical/Work** (High Adherence)
   - Strict fact-based responses
   - Citations required
   - No creative inference

2. **Creative Writing** (Low Adherence)
   - Creative and expansive responses
   - Inference encouraged
   - Flexible interpretation

3. **Research** (Medium Adherence)
   - Balanced approach
   - Some inference allowed
   - Academic tone

## API Endpoints

### Document Management
- `POST /api/v1/documents/upload` - Upload a document
- `GET /api/v1/documents/{id}` - Get document details
- `DELETE /api/v1/documents/{id}` - Delete a document

### Knowledge Graph
- `GET /api/v1/graph/concepts` - List concepts
- `POST /api/v1/graph/connections` - Create connections
- `GET /api/v1/graph/suggestions/{document_id}` - Get AI suggestions

### Environments
- `POST /api/v1/environments` - Create environment
- `PUT /api/v1/environments/{id}` - Update settings
- `GET /api/v1/environments/{id}/stats` - Get statistics

### Query & Response
- `POST /api/v1/query` - Submit a query
- `GET /api/v1/query/history` - Get query history

## Development

### Backend Development

```bash
cd backend
pip install -r requirements.txt
python -m spacy download en_core_web_sm
uvicorn main:app --reload
```

### Frontend Development

```bash
cd frontend
npm install
npm run dev
```

### Running Tests

```bash
# Backend tests
cd backend
pytest

# Frontend tests
cd frontend
npm test
```

## Deployment

### AWS Deployment

1. Set up infrastructure with Terraform:
```bash
cd infrastructure/aws
terraform init
terraform apply
```

2. Deploy with GitHub Actions:
```bash
git push origin main
```

### Kubernetes Deployment

```bash
kubectl apply -f k8s/
```

## Performance Optimization

- **Caching**: Query results cached in Redis
- **Async Processing**: Document processing in background
- **Graph Indexes**: Optimized Neo4j queries
- **CDN**: Static assets served via CloudFront

## Security

- JWT-based authentication
- Role-based access control
- Data encryption at rest and in transit
- API rate limiting
- Environment isolation

## Monitoring

- Prometheus metrics at `/metrics`
- Structured logging with correlation IDs
- Sentry integration for error tracking
- Custom dashboards in Grafana

## Contributing

Please read CONTRIBUTING.md for details on our code of conduct and the process for submitting pull requests.

## License

This project is licensed under the MIT License - see the LICENSE file for details.