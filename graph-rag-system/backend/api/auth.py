from datetime import datetime, timedelta
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from neo4j import AsyncSession
from jose import JWTError, jwt
import logging

from ..models import User, UserCreate, UserResponse
from ..core.auth import (
    verify_password, get_password_hash, create_access_token,
    create_refresh_token, get_current_user
)
from ..core.database import get_db
from ..config import settings
from ..utils import convert_neo4j_record, prepare_neo4j_properties

logger = logging.getLogger(__name__)


router = APIRouter()


@router.post("/register", response_model=UserResponse)
async def register(
    user_create: UserCreate,
    session: AsyncSession = Depends(get_db)
):
    """Register a new user"""
    
    # Check if user already exists
    check_query = """
    MATCH (u:User)
    WHERE u.email = $email OR u.username = $username
    RETURN u
    LIMIT 1
    """
    
    # Debug logging
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"Checking for existing user - email: {user_create.email}, username: {user_create.username}")
    
    result = await session.run(check_query, email=user_create.email, username=user_create.username)
    existing_user = await result.single()
    
    if existing_user:
        user_node = existing_user["u"]
        if hasattr(user_node, '_properties'):
            existing_data = user_node._properties
        else:
            existing_data = user_node
            
        # Check which field matched
        if existing_data.get("email") == user_create.email:
            detail = f"Email '{user_create.email}' is already registered"
        else:
            detail = f"Username '{user_create.username}' is already taken"
            
        logger.warning(f"User already exists - {detail}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail
        )
    
    # Create new user
    user_id = str(uuid4())
    hashed_password = get_password_hash(user_create.password)
    
    create_query = """
    CREATE (u:User {
        id: $id,
        email: $email,
        username: $username,
        full_name: $full_name,
        hashed_password: $hashed_password,
        role: 'user',
        is_active: true,
        is_verified: false,
        created_at: datetime(),
        settings: ''
    })
    RETURN u
    """
    
    result = await session.run(
        create_query,
        id=user_id,
        email=user_create.email,
        username=user_create.username,
        full_name=user_create.full_name,
        hashed_password=hashed_password
    )
    
    record = await result.single()
    user_data = convert_neo4j_record(record["u"])
    
    # Convert Neo4J node to User model
    return UserResponse(
        id=user_data["id"],
        email=user_data["email"],
        username=user_data["username"],
        full_name=user_data["full_name"],
        role=user_data["role"],
        is_active=user_data["is_active"],
        is_verified=user_data["is_verified"],
        created_at=user_data["created_at"],
        last_login=user_data.get("last_login")
    )


@router.post("/login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_db)
):
    """Login and receive access token"""
    
    # Find user by username
    query = """
    MATCH (u:User {username: $username})
    RETURN u
    """
    result = await session.run(query, username=form_data.username)
    record = await result.single()
    
    if not record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_node = record["u"]
    # Convert Neo4j node to dictionary
    user_data = convert_neo4j_record(user_node)
    
    # Verify password
    if not verify_password(form_data.password, user_data["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Update last login
    update_query = """
    MATCH (u:User {id: $user_id})
    SET u.last_login = datetime()
    RETURN u
    """
    await session.run(update_query, user_id=user_data["id"])
    
    # Create tokens
    logger.info(f"Creating tokens for user: {user_data['id']}")
    access_token = create_access_token(data={"sub": user_data["id"]})
    refresh_token = create_refresh_token(data={"sub": user_data["id"]})
    
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer"
    }


@router.post("/refresh")
async def refresh_token(
    refresh_token: str,
    session: AsyncSession = Depends(get_db)
):
    """Refresh access token"""
    try:
        payload = jwt.decode(
            refresh_token,
            settings.secret_key,
            algorithms=[settings.algorithm]
        )
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    
    # Verify user still exists
    query = """
    MATCH (u:User {id: $user_id})
    RETURN u
    """
    result = await session.run(query, user_id=user_id)
    record = await result.single()
    
    if not record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    # Create new access token
    access_token = create_access_token(data={"sub": user_id})
    
    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """Get current user information"""
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        full_name=current_user.full_name,
        role=current_user.role,
        is_active=current_user.is_active,
        is_verified=current_user.is_verified,
        created_at=current_user.created_at,
        last_login=current_user.last_login
    )