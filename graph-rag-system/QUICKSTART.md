# Graph RAG System - Quick Start Guide

## Prerequisites

- Docker and Docker Compose
- Python 3.11+
- Node.js 18+
- Git

## Quick Setup (Development)

1. **Clone and navigate to the project**
   ```bash
   cd graph-rag-system
   ```

2. **Set up environment variables**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` file with your settings:
   - `NEO4J_PASSWORD=your_neo4j_password`
   - `SECRET_KEY=your_secret_key_here`
   - At least one LLM API key (OpenAI or Anthropic)

3. **Start infrastructure services**
   ```bash
   docker-compose -f docker-compose.dev.yml up -d
   ```

4. **Set up the backend**
   ```bash
   cd backend
   python -m venv venv
   
   # Windows:
   venv\Scripts\activate
   # Linux/Mac:
   source venv/bin/activate
   
   pip install -r requirements.txt
   python -m spacy download en_core_web_sm
   ```

5. **Set up the frontend**
   ```bash
   cd ../frontend
   npm install
   ```

## Running the Application

### Start Backend Server
```bash
cd backend
# Make sure venv is activated
uvicorn main:app --reload
```
Backend will be available at: http://localhost:8000

### Start Frontend Development Server
```bash
cd frontend
npm run dev
```
Frontend will be available at: http://localhost:3000

## Service URLs

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs
- **Neo4j Browser**: http://localhost:7474 (user: neo4j, password: from .env)
- **PostgreSQL**: localhost:5432 (user: postgres, password: password123)
- **Redis**: localhost:6379

## First Steps

1. **Create a user account**:
   ```bash
   curl -X POST http://localhost:8000/api/v1/auth/register \
     -H "Content-Type: application/json" \
     -d '{
       "email": "admin@example.com",
       "username": "admin",
       "password": "password123",
       "full_name": "Admin User"
     }'
   ```

2. **Login** via the web interface at http://localhost:3000

3. **Create an environment** from the Environments page

4. **Upload a document** from the Documents page

5. **Query your documents** from the Query Interface

## Troubleshooting

### Backend Issues
- Check that all services are running: `docker-compose -f docker-compose.dev.yml ps`
- Check logs: `docker-compose -f docker-compose.dev.yml logs`
- Ensure Python virtual environment is activated
- Verify `.env` file has all required variables

### Frontend Issues
- Clear browser cache and cookies
- Check console for errors
- Ensure backend is running and accessible
- Try `npm install` again if dependencies are missing

### Database Connection Issues
- Verify Neo4j is running: http://localhost:7474
- Check PostgreSQL: `docker-compose -f docker-compose.dev.yml logs postgres`
- Ensure passwords in `.env` match docker-compose configuration

## Next Steps

- Read the full README.md for detailed documentation
- Explore the API documentation at http://localhost:8000/docs
- Configure additional LLM providers
- Set up cloud storage (S3/GCS) for production use