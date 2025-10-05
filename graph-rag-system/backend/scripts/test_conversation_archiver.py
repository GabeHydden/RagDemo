#!/usr/bin/env python
"""
Test script for the conversation archiver service.
Run this to test the archival functionality.
"""
import asyncio
import sys
import os

# Add parent directory to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.conversation_archiver import ConversationArchiver
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


async def test_archiver():
    """Test the conversation archiver functionality."""
    
    # Create archiver instance
    archiver = ConversationArchiver(
        stale_hours=1,  # Archive conversations older than 1 hour
        batch_size=10   # Process up to 10 conversations at a time
    )
    
    print("\n=== Testing Conversation Archiver ===\n")
    
    # 1. First, do a dry run to see what would be archived
    print("1. Running dry run to preview archivable conversations...")
    dry_run_result = await archiver.run_archival_process(dry_run=True)
    
    print(f"\nDry run results:")
    print(f"  - Conversations found: {dry_run_result['conversations_found']}")
    
    if dry_run_result['conversations_found'] > 0:
        print(f"  - Total queries to archive: {dry_run_result.get('total_queries', 0)}")
        print("\n  Sample conversations to archive:")
        for conv in dry_run_result.get('conversations_to_archive', [])[:3]:
            print(f"    - User: {conv['user_id'][:8]}... | "
                  f"Environment: {conv['environment_id'][:8]}... | "
                  f"Queries: {conv['query_count']} | "
                  f"Last Updated: {conv['last_updated']}")
    
    # 2. Ask user if they want to proceed with actual archival
    if dry_run_result['conversations_found'] > 0:
        response = input("\nDo you want to proceed with actual archival? (yes/no): ")
        
        if response.lower() == 'yes':
            print("\n2. Running actual archival process...")
            actual_result = await archiver.run_archival_process(dry_run=False)
            
            print(f"\nArchival results:")
            print(f"  - Conversations archived: {actual_result['conversations_archived']}")
            print(f"  - Errors encountered: {actual_result['errors']}")
            
            if actual_result['archived_document_ids']:
                print(f"\n  Created document IDs:")
                for doc_id in actual_result['archived_document_ids'][:5]:
                    print(f"    - {doc_id}")
        else:
            print("\nArchival cancelled.")
    else:
        print("\nNo conversations found that need archiving.")
    
    # 3. Test finding stale conversations with different time windows
    print("\n3. Testing with different time windows...")
    for hours in [0.5, 1, 2, 4, 8, 24]:
        archiver.stale_hours = hours
        conversations = await archiver.find_stale_conversations(limit=5)
        print(f"  - Stale after {hours} hours: {len(conversations)} conversations found")
    
    print("\n=== Test Complete ===\n")


async def test_single_conversation_format():
    """Test formatting a single conversation."""
    
    archiver = ConversationArchiver()
    
    # Create a sample conversation
    sample_conversation = {
        "user_id": "user123456789",
        "environment_id": "env987654321",
        "last_updated": "2024-01-20T10:30:00",
        "query_count": 3,
        "queries": [
            {
                "id": "q1",
                "query_text": "What is machine learning?",
                "response_text": "Machine learning is a subset of artificial intelligence...",
                "created_at": "2024-01-20T09:00:00",
                "metadata": {"model": "gpt-4"}
            },
            {
                "id": "q2",
                "query_text": "Can you give me an example?",
                "response_text": "Sure! A common example of machine learning is...",
                "created_at": "2024-01-20T09:15:00",
                "metadata": {"model": "gpt-4"}
            },
            {
                "id": "q3",
                "query_text": "How do I get started with ML?",
                "response_text": "To get started with machine learning, you should...",
                "created_at": "2024-01-20T09:30:00",
                "metadata": {"model": "gpt-4"}
            }
        ]
    }
    
    print("\n=== Testing Conversation Formatting ===\n")
    
    formatted_content = await archiver.format_conversation_document(sample_conversation)
    
    print("Formatted conversation document:")
    print("-" * 60)
    print(formatted_content[:1000] + "..." if len(formatted_content) > 1000 else formatted_content)
    print("-" * 60)
    
    print("\n=== Format Test Complete ===\n")


if __name__ == "__main__":
    # Run tests
    print("Select test to run:")
    print("1. Test full archival process")
    print("2. Test conversation formatting only")
    
    choice = input("\nEnter choice (1 or 2): ")
    
    if choice == "1":
        asyncio.run(test_archiver())
    elif choice == "2":
        asyncio.run(test_single_conversation_format())
    else:
        print("Invalid choice. Please run the script again.")