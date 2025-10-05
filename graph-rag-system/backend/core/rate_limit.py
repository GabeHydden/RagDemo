from datetime import datetime, timedelta
from typing import Optional
from fastapi import HTTPException, status, Request
import logging

logger = logging.getLogger(__name__)

try:
    import redis.asyncio as redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False

from ..config import settings


class RateLimiter:
    def __init__(self):
        self.redis_client = None
        self.enabled = False
        
        # Check if Redis is configured
        if hasattr(settings, 'redis_url') and settings.redis_url and REDIS_AVAILABLE:
            self.enabled = True
        
    async def get_redis(self):
        if not self.enabled:
            return None
            
        if not self.redis_client:
            try:
                self.redis_client = await redis.from_url(settings.redis_url)
            except Exception as e:
                logger.warning(f"Failed to connect to Redis: {e}")
                self.enabled = False
        return self.redis_client
    
    async def check_rate_limit(
        self,
        request: Request,
        user_id: Optional[str] = None,
        per_minute: Optional[int] = None,
        per_hour: Optional[int] = None
    ):
        """Check rate limit for user or IP"""
        
        # If rate limiting is disabled, always allow
        if not self.enabled:
            return True
            
        per_minute = per_minute or getattr(settings, 'rate_limit_per_minute', 60)
        per_hour = per_hour or getattr(settings, 'rate_limit_per_hour', 1000)
        
        # Get identifier (user ID or IP)
        identifier = user_id or request.client.host
        
        # Get Redis client
        redis_client = await self.get_redis()
        if not redis_client:
            return True  # Allow if Redis is not available
        
        # Check minute limit
        minute_key = f"rate_limit:minute:{identifier}"
        minute_count = await redis_client.incr(minute_key)
        
        if minute_count == 1:
            await redis_client.expire(minute_key, 60)
        
        if minute_count > per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded: {per_minute} requests per minute"
            )
        
        # Check hour limit
        hour_key = f"rate_limit:hour:{identifier}"
        hour_count = await redis_client.incr(hour_key)
        
        if hour_count == 1:
            await redis_client.expire(hour_key, 3600)
        
        if hour_count > per_hour:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded: {per_hour} requests per hour"
            )
        
        return True