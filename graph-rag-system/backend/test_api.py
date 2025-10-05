#!/usr/bin/env python
"""Test API endpoints"""
import requests
import json
from datetime import datetime

BASE_URL = "http://localhost:8000"

def test_health():
    """Test health endpoint"""
    print("Testing health endpoint...")
    response = requests.get(f"{BASE_URL}/")
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}\n")

def test_register():
    """Test user registration"""
    print("Testing user registration...")
    
    # Generate unique username
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    user_data = {
        "email": f"test_{timestamp}@example.com",
        "username": f"testuser_{timestamp}",
        "password": "testpassword123",
        "full_name": "Test User"
    }
    
    response = requests.post(
        f"{BASE_URL}/api/v1/auth/register",
        json=user_data
    )
    
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        print(f"Success! User created: {response.json()}")
    else:
        print(f"Error: {response.text}")
    
    return user_data if response.status_code == 200 else None

def test_login(user_data):
    """Test user login"""
    if not user_data:
        print("\nSkipping login test - no user data")
        return None
        
    print("\nTesting user login...")
    
    # OAuth2 password form requires form data, not JSON
    login_data = {
        "username": user_data["username"],
        "password": user_data["password"]
    }
    
    response = requests.post(
        f"{BASE_URL}/api/v1/auth/login",
        data=login_data  # form data, not json
    )
    
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        token_data = response.json()
        print(f"Success! Access token received")
        return token_data["access_token"]
    else:
        print(f"Error: {response.text}")
        return None

def test_authenticated_endpoint(token):
    """Test authenticated endpoint"""
    if not token:
        print("\nSkipping authenticated test - no token")
        return
        
    print("\nTesting authenticated endpoint (/me)...")
    
    headers = {
        "Authorization": f"Bearer {token}"
    }
    
    response = requests.get(
        f"{BASE_URL}/api/v1/auth/me",
        headers=headers
    )
    
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        print(f"Success! User info: {json.dumps(response.json(), indent=2)}")
    else:
        print(f"Error: {response.text}")

def main():
    """Run all tests"""
    print("=" * 60)
    print("Testing Graph RAG System API")
    print("=" * 60)
    
    # Test health
    test_health()
    
    # Test auth flow
    user_data = test_register()
    token = test_login(user_data)
    test_authenticated_endpoint(token)
    
    print("\n" + "=" * 60)
    print("Tests completed!")
    print("=" * 60)

if __name__ == "__main__":
    main()