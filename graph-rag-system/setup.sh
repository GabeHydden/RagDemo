#!/bin/bash

echo "🚀 Setting up Graph RAG System..."

# Check if .env exists
if [ ! -f .env ]; then
    echo "📋 Creating .env file from template..."
    cp .env.example .env
    echo "⚠️  Please edit .env file with your API keys and settings"
    echo "   Required: NEO4J_PASSWORD, SECRET_KEY, and at least one LLM API key"
    exit 1
fi

# Create necessary directories
echo "📁 Creating directories..."
mkdir -p data/documents data/logs

# Start infrastructure services only
echo "🐳 Starting infrastructure services..."
docker-compose -f docker-compose.dev.yml up -d

# Wait for services to be ready
echo "⏳ Waiting for services to start..."
sleep 10

# Install Python dependencies locally for development
echo "📦 Installing Python dependencies..."
cd backend
python -m venv venv
source venv/bin/activate || venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm

# Install frontend dependencies
echo "📦 Installing frontend dependencies..."
cd ../frontend
npm install

echo "✅ Setup complete!"
echo ""
echo "To start the development servers:"
echo "1. Backend: cd backend && uvicorn main:app --reload"
echo "2. Frontend: cd frontend && npm run dev"
echo ""
echo "Services running:"
echo "- Neo4j Browser: http://localhost:7474"
echo "- PostgreSQL: localhost:5432"
echo "- Redis: localhost:6379"