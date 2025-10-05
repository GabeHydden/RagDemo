from typing import List, Dict, Optional, Any
from abc import ABC, abstractmethod
import asyncio
from datetime import datetime
import json

import openai
from anthropic import AsyncAnthropic
from langchain.prompts import PromptTemplate
from langchain.schema import BaseMessage, HumanMessage, SystemMessage

from ..models import Environment, EnvironmentSettings, PersonalitySettings, Tone
from ..config import settings


class LLMProvider(ABC):
    """Abstract base class for LLM providers"""
    
    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        response_format: Optional[str] = None
    ) -> str:
        pass
    
    @abstractmethod
    async def generate_with_citations(
        self,
        system_prompt: str,
        user_prompt: str,
        context: List[Dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None
    ) -> Dict[str, Any]:
        pass


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str):
        openai.api_key = api_key
        self.client = openai.AsyncOpenAI(api_key=api_key)
    
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        response_format: Optional[str] = None
    ) -> str:
        kwargs = {
            "model": "gpt-4-turbo-preview",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": temperature,
        }
        
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
            
        if response_format == "json":
            kwargs["response_format"] = {"type": "json_object"}
        
        response = await self.client.chat.completions.create(**kwargs)
        return response.choices[0].message.content
    
    async def generate_with_citations(
        self,
        system_prompt: str,
        user_prompt: str,
        context: List[Dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None
    ) -> Dict[str, Any]:
        # Format context for inclusion
        context_str = self._format_context(context)
        
        enhanced_prompt = f"""
Based on the following context, answer the user's question. Include citations in the format [1], [2], etc.

Context:
{context_str}

User Question: {user_prompt}

Instructions:
- Answer based primarily on the provided context
- Include citations for factual claims
- If information is not in the context, state that clearly
"""
        
        response = await self.generate(
            system_prompt=system_prompt,
            user_prompt=enhanced_prompt,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        # Extract citations
        citations = self._extract_citations(response, context)
        
        return {
            "response": response,
            "citations": citations,
            "model": "gpt-4-turbo-preview"
        }
    
    def _format_context(self, context: List[Dict[str, Any]]) -> str:
        formatted = []
        for i, ctx in enumerate(context, 1):
            chunk = ctx.get("chunk", {})
            formatted.append(f"[{i}] {chunk.get('text', '')}")
        return "\n\n".join(formatted)
    
    def _extract_citations(self, response: str, context: List[Dict[str, Any]]) -> List[Dict]:
        citations = []
        # Simple extraction - would be more sophisticated in production
        import re
        pattern = r'\[(\d+)\]'
        matches = re.findall(pattern, response)
        
        for match in set(matches):
            idx = int(match) - 1
            if 0 <= idx < len(context):
                ctx = context[idx]
                citations.append({
                    "index": idx + 1,
                    "document_id": ctx.get("chunk", {}).get("document_id"),
                    "chunk_id": ctx.get("chunk", {}).get("id"),
                    "text_preview": ctx.get("chunk", {}).get("text", "")[:100] + "..."
                })
        
        return citations


class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: str):
        self.client = AsyncAnthropic(api_key=api_key)
    
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        response_format: Optional[str] = None
    ) -> str:
        kwargs = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": max_tokens or 8192,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": user_prompt}
            ]
        }
        
        if response_format == "json":
            kwargs["system"] = f"{system_prompt}\n\nIMPORTANT: You must respond with valid JSON only. Do not include any text before or after the JSON."
        
        response = await self.client.messages.create(**kwargs)
        return response.content[0].text
    
    async def generate_with_citations(
        self,
        system_prompt: str,
        user_prompt: str,
        context: List[Dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None
    ) -> Dict[str, Any]:
        # Format context for inclusion
        context_str = self._format_context(context)
        
        enhanced_prompt = f"""
Based on the following context, answer the user's question. Include citations in the format [1], [2], etc.

Context:
{context_str}

User Question: {user_prompt}

Instructions:
- Answer based primarily on the provided context
- Include citations for factual claims using [n] format
- If information is not in the context, state that clearly
- Be precise and accurate
"""
        
        response = await self.generate(
            system_prompt=system_prompt,
            user_prompt=enhanced_prompt,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        # Extract citations
        citations = self._extract_citations(response, context)
        
        return {
            "response": response,
            "citations": citations,
            "model": "claude-sonnet-4-20250514"
        }
    
    def _format_context(self, context: List[Dict[str, Any]]) -> str:
        formatted = []
        for i, ctx in enumerate(context, 1):
            chunk = ctx.get("chunk", {})
            formatted.append(f"[{i}] {chunk.get('text', '')}")
        return "\n\n".join(formatted)
    
    def _extract_citations(self, response: str, context: List[Dict[str, Any]]) -> List[Dict]:
        citations = []
        import re
        pattern = r'\[(\d+)\]'
        matches = re.findall(pattern, response)
        
        for match in set(matches):
            idx = int(match) - 1
            if 0 <= idx < len(context):
                ctx = context[idx]
                citations.append({
                    "index": idx + 1,
                    "document_id": ctx.get("chunk", {}).get("document_id"),
                    "chunk_id": ctx.get("chunk", {}).get("id"),
                    "text_preview": ctx.get("chunk", {}).get("text", "")[:100] + "..."
                })
        
        return citations


class LLMService:
    def __init__(self):
        self.providers = {}
        if settings.openai_api_key:
            self.providers["openai"] = OpenAIProvider(settings.openai_api_key)
        if settings.anthropic_api_key:
            self.providers["anthropic"] = AnthropicProvider(settings.anthropic_api_key)
        self.default_provider = settings.default_llm_provider
    
    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        response_format: Optional[str] = None,
        provider: Optional[str] = None
    ) -> str:
        """Generate a basic response from LLM."""
        provider_name = provider or self.default_provider
        if provider_name not in self.providers:
            raise ValueError(f"Unknown provider: {provider_name}")
        
        provider_instance = self.providers[provider_name]
        return await provider_instance.generate(
            system_prompt=system_prompt,
            user_prompt=prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format
        )
    
    async def generate_response(
        self,
        query: str,
        context: List[Dict[str, Any]],
        environment: Environment,
        provider: Optional[str] = None
    ) -> Dict[str, Any]:
        """Generate a response based on query and context"""
        
        provider_name = provider or self.default_provider
        if provider_name not in self.providers:
            raise ValueError(f"Unknown provider: {provider_name}")
        
        llm = self.providers[provider_name]
        
        # Build system prompt based on environment settings
        system_prompt = self._build_system_prompt(environment)
        
        # Adjust temperature based on adherence level
        temperature = 1.0 - (environment.settings.adherence_level * 0.5)
        
        # Generate response with citations if required
        if environment.settings.response_constraints.citation_required:
            result = await llm.generate_with_citations(
                system_prompt=system_prompt,
                user_prompt=query,
                context=context,
                temperature=temperature,
                max_tokens=environment.settings.response_constraints.max_length
            )
        else:
            response = await llm.generate(
                system_prompt=system_prompt,
                user_prompt=self._build_user_prompt(query, context, environment),
                temperature=temperature,
                max_tokens=environment.settings.response_constraints.max_length
            )
            result = {
                "response": response,
                "citations": [],
                "model": provider_name
            }
        
        # Apply confidence filtering
        if environment.settings.response_constraints.confidence_threshold > 0.7:
            result["response"] = self._add_confidence_markers(
                result["response"],
                context,
                environment.settings.response_constraints.confidence_threshold
            )
        
        # Add metadata
        result["metadata"] = {
            "environment_id": environment.id,
            "adherence_level": environment.settings.adherence_level,
            "temperature": temperature,
            "timestamp": datetime.utcnow().isoformat(),
            "context_chunks_used": len(context)
        }
        
        return result
    
    def _build_system_prompt(self, environment: Environment) -> str:
        """Build system prompt based on environment settings"""
        
        personality = environment.settings.personality
        constraints = environment.settings.response_constraints
        
        # Base prompt with optional AI name
        if environment.settings.ai_name:
            prompt_parts = [
                f"You are {environment.settings.ai_name}, a knowledgeable assistant with access to a curated knowledge base."
            ]
        else:
            prompt_parts = [
                "You are a knowledgeable assistant with access to a curated knowledge base."
            ]
        
        # Tone settings
        tone_prompts = {
            Tone.PROFESSIONAL: "Maintain a professional, formal tone suitable for business or academic contexts.",
            Tone.CONVERSATIONAL: "Use a friendly, conversational tone while remaining informative.",
            Tone.ACADEMIC: "Write in an academic style with precise terminology and structured arguments.",
            Tone.CREATIVE: "Be creative and engaging while conveying information effectively."
        }
        prompt_parts.append(tone_prompts.get(personality.tone, ""))
        
        # Formality level
        if personality.formality > 0.8:
            prompt_parts.append("Use formal language and avoid contractions or colloquialisms.")
        elif personality.formality < 0.3:
            prompt_parts.append("Use casual, approachable language.")
        
        # Verbosity
        if personality.verbosity > 0.7:
            prompt_parts.append("Provide detailed, comprehensive answers with thorough explanations.")
        elif personality.verbosity < 0.3:
            prompt_parts.append("Be concise and to the point, avoiding unnecessary details.")
        
        # Examples and analogies
        if personality.use_examples:
            prompt_parts.append("Include relevant examples to illustrate your points.")
        if personality.use_analogies:
            prompt_parts.append("Use analogies and metaphors to explain complex concepts.")
        
        # Adherence level
        if environment.settings.adherence_level > 0.8:
            prompt_parts.append(
                "IMPORTANT: Base your answers STRICTLY on the provided context. "
                "Do not include information not explicitly stated in the context. "
                "If asked about something not in the context, clearly state that you don't have that information."
            )
        elif environment.settings.adherence_level > 0.5:
            prompt_parts.append(
                "Primarily base your answers on the provided context, but you may make reasonable inferences "
                "when clearly indicated."
            )
        else:
            prompt_parts.append(
                "Use the provided context as a foundation, but feel free to expand with related knowledge "
                "and creative insights."
            )
        
        # Inference settings
        if not environment.settings.inference_allowed:
            prompt_parts.append("Do not make inferences beyond what is explicitly stated.")
        elif constraints.max_inference_steps == 0:
            prompt_parts.append("Stick to direct information without inferential reasoning.")
        else:
            prompt_parts.append(
                f"You may make up to {constraints.max_inference_steps} levels of logical inference from the provided information."
            )
        
        # Citation requirements
        if constraints.citation_required:
            prompt_parts.append(
                "Always cite your sources using [n] format, where n is the context number."
            )
        
        # Custom system prompt override (if set)
        if environment.settings.system_prompt:
            if environment.settings.ai_name:
                prompt_parts.insert(0, f"You are {environment.settings.ai_name}.")
            prompt_parts.append(environment.settings.system_prompt)
        
        # Custom instructions (additional context)
        if environment.settings.custom_instructions:
            prompt_parts.append(f"Additional instructions: {environment.settings.custom_instructions}")
        
        return "\n\n".join(prompt_parts)
    
    def _build_user_prompt(
        self,
        query: str,
        context: List[Dict[str, Any]],
        environment: Environment
    ) -> str:
        """Build user prompt with context"""
        
        if not context:
            return f"{query}\n\nNote: No relevant context was found in the knowledge base."
        
        # Format context
        context_parts = []
        for i, ctx in enumerate(context, 1):
            chunk = ctx.get("chunk", {})
            relevance = ctx.get("score", 0)
            
            # Include relevance indicator for low adherence
            if environment.settings.adherence_level < 0.5:
                relevance_indicator = "⭐" * int(relevance * 5)
                context_parts.append(
                    f"[{i}] {relevance_indicator} {chunk.get('text', '')}"
                )
            else:
                context_parts.append(f"[{i}] {chunk.get('text', '')}")
        
        context_str = "\n\n".join(context_parts)
        
        return f"""Context from knowledge base:
{context_str}

User Question: {query}

Please answer based on the above context."""
    
    def _add_confidence_markers(
        self,
        response: str,
        context: List[Dict[str, Any]],
        threshold: float
    ) -> str:
        """Add confidence markers to response"""
        
        # This is a simplified version - in production would use NLP
        # to identify claims and assess their support in context
        
        low_confidence_phrases = [
            "likely", "probably", "might", "could be", "appears to",
            "suggests", "indicates", "possibly"
        ]
        
        high_confidence_phrases = [
            "certainly", "definitely", "clearly", "undoubtedly",
            "conclusively", "proven", "established"
        ]
        
        # If adherence is high and confidence threshold is high,
        # add markers for uncertain statements
        if threshold > 0.8:
            modified_response = response
            for phrase in high_confidence_phrases:
                if phrase in modified_response.lower() and "[" not in modified_response:
                    # Check if claim is well-supported
                    # This is simplified - would be more sophisticated
                    modified_response = modified_response.replace(
                        phrase,
                        f"{phrase} [confidence: medium]"
                    )
            
            return modified_response
        
        return response
    
    async def generate_with_context(
        self,
        query: str,
        context: List[Dict[str, Any]],
        environment_settings: Dict[str, Any],
        provider: Optional[str] = None
    ) -> Dict[str, Any]:
        """Generate a response with context for WebSocket conversations"""
        from ..models import Environment, EnvironmentSettings
        
        provider_name = provider or self.default_provider
        if provider_name not in self.providers:
            raise ValueError(f"Unknown provider: {provider_name}")
        
        llm = self.providers[provider_name]
        
        env_settings_obj = EnvironmentSettings(**environment_settings)
        
        temp_env = Environment(
            id="temp",
            name="temp",
            owner_id="temp",
            settings=env_settings_obj
        )
        
        system_prompt = self._build_system_prompt(temp_env)
        
        temperature = 1.0 - (env_settings_obj.adherence_level * 0.5)
        
        if env_settings_obj.response_constraints.citation_required:
            result = await llm.generate_with_citations(
                system_prompt=system_prompt,
                user_prompt=query,
                context=context,
                temperature=temperature,
                max_tokens=env_settings_obj.response_constraints.max_length
            )
        else:
            response = await llm.generate(
                system_prompt=system_prompt,
                user_prompt=self._build_user_prompt(query, context, temp_env),
                temperature=temperature,
                max_tokens=env_settings_obj.response_constraints.max_length
            )
            result = {
                "response": response,
                "citations": [],
                "model": provider_name
            }
        
        return result