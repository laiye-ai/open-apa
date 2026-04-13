import os
import logging
import backoff

logger = logging.getLogger(__name__)
from typing import Tuple
from anthropic import Anthropic
from openai import (
    APIConnectionError,
    APIError,
    OpenAI,
    RateLimitError,
)

class LMMEngine:
    def __init__(self, max_tokens: int = None, timeout: float = 600.0):
        self.max_tokens = max_tokens
        self.timeout = timeout

    @staticmethod
    def split_thinking_response(full_response: str) -> Tuple[str, str]:
        try:
            # Check if thoughts tag exists
            start_t = full_response.find("<thoughts>")
            end_t = full_response.find("</thoughts>")
            if start_t != -1 and end_t != -1:
                thoughts = full_response[start_t + 10 : end_t].strip()
            else:
                thoughts = ""
            
            # Check if answer tag exists
            start_a = full_response.find("<answer>")
            end_a = full_response.find("</answer>")
            if start_a != -1 and end_a != -1:
                answer = full_response[start_a + 8 : end_a].strip()
            else:
                # Fallback: if no answer tags, return full response as answer (stripped of thoughts block)
                if start_t != -1 and end_t != -1:
                    # Remove the thoughts block including tags
                    temp_response = full_response[:start_t] + full_response[end_t + 11:]
                    answer = temp_response.strip()
                else:
                    answer = full_response.strip()

            return answer, thoughts
        except Exception as e:
            return full_response, ""

    def count_tokens(self, messages: list) -> int:
        """
        Calculate the number of prompt tokens for the given messages.
        """
        raise NotImplementedError("count_tokens is not implemented for this engine")

    def is_max_tokens_exceeded(self, messages: list, max_tokens: int = None) -> bool:
        """
        Check if the current messages exceed the maximum token limit.
        """
        raise NotImplementedError("is_max_tokens_exceeded is not implemented for this engine")

class LMMEngineOpenAI(LMMEngine):
    def __init__(
        self,
        base_url=None,
        api_key=None,
        model=None,
        rate_limit=-1,
        temperature=None,
        organization=None,
        max_tokens=None,
        timeout=600.0,
        **kwargs,
    ):
        assert model is not None, "model must be provided"
        self.model = model
        self.base_url = base_url
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if self.api_key is None:
            raise ValueError(
                "An API Key needs to be provided in either the api_key parameter or as an environment variable named OPENAI_API_KEY"
            )
        self.organization = organization or os.getenv("OPENAI_ORG_ID")
        self.request_interval = 0 if rate_limit == -1 else 60.0 / rate_limit
        self.temperature = temperature
        
        if not self.base_url:
            self.llm_client = OpenAI(api_key=self.api_key, organization=self.organization)
        else:
            self.llm_client = OpenAI(
                base_url=self.base_url, api_key=self.api_key, organization=self.organization
            )
        super().__init__(max_tokens=max_tokens, timeout=timeout)
        
        if self.max_tokens is None:
            # Default OpenAI token limits roughly
            if "gpt-4" in self.model or "gpt-4o" in self.model:
                self.max_tokens = 120000
            elif "o1" in self.model or "o3" in self.model:
                self.max_tokens = 200000
            elif self.model.startswith("gemini-3.1-pro"):
                self.max_tokens = 1048576
            else:
                self.max_tokens = 8000

    @backoff.on_exception(
        backoff.expo, (APIConnectionError, APIError, RateLimitError), max_time=60
    )
    def generate(self, messages, temperature=0.0, max_new_tokens=None, **kwargs):
        # Use instance temperature if set, otherwise function argument
        temp = self.temperature if self.temperature is not None else temperature

        response = self.llm_client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temp,
                # max_completion_tokens=max_new_tokens, # OpenAI strict adherence might prefer this or max_tokens depending on versions/models
                timeout=self.timeout,
                **kwargs,
            )
        
        usage = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "reasoning_tokens": 0,
        }

        if hasattr(response, "usage") and response.usage:
            usage["input_tokens"] = response.usage.prompt_tokens
            usage["output_tokens"] = response.usage.completion_tokens
            
            # Detailed usage tracking
            if hasattr(response.usage, "prompt_tokens_details") and response.usage.prompt_tokens_details:
                 if hasattr(response.usage.prompt_tokens_details, "cached_tokens"):
                    usage["cached_input_tokens"] = response.usage.prompt_tokens_details.cached_tokens
            
            if hasattr(response.usage, "completion_tokens_details") and response.usage.completion_tokens_details:
                if hasattr(response.usage.completion_tokens_details, "reasoning_tokens"):
                    usage["reasoning_tokens"] = response.usage.completion_tokens_details.reasoning_tokens
            
        full_content = response.choices[0].message.content
        logger.info(f"[{self.__class__.__name__}] full_content: {full_content}")

        if full_content is None:
            raise ValueError("lmm return is None")

        answer, thoughts = self.split_thinking_response(full_content)
        
        if thoughts:
            logger.info(f"[{self.__class__.__name__}] thoughts: {thoughts}")
        logger.info(f"[{self.__class__.__name__}] answer: {answer}")
        logger.info(f"[{self.__class__.__name__}] usage: {usage}")
        
        return answer, thoughts, usage
    
    @backoff.on_exception(
        backoff.expo, (APIConnectionError, APIError, RateLimitError), max_time=60
    )
    def generate_with_thinking(
        self, messages, temperature=0.0, max_new_tokens=None, **kwargs
    ):
        """Generate with thinking support, reusing standard generate logic for OpenAI as split_thinking_response handles format"""
        return self.generate(messages, temperature, max_new_tokens, **kwargs)

    def count_tokens(self, messages: list) -> int:
        try:
            import tiktoken
        except ImportError:
            # Fallback instead of raising an error to avoid runtime crash.
            return self._fast_fallback_text_count(messages)
        
        try:
            encoding = tiktoken.encoding_for_model(self.model)
        except KeyError:
            encoding = tiktoken.get_encoding("cl100k_base")

        num_tokens = 0
        for message in messages:
            num_tokens += 3  # Start of message: <|start|>role\n
            if "content" in message:
                content = message["content"]
                if isinstance(content, str):
                    num_tokens += len(encoding.encode(content))
                elif isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict):
                            if item.get("type") == "text":
                                num_tokens += len(encoding.encode(item.get("text", "")))
                            elif item.get("type") == "image_url":
                                image_url_dict = item.get("image_url", {})
                                url = image_url_dict if isinstance(image_url_dict, str) else image_url_dict.get("url", "")
                                detail = image_url_dict.get("detail", "auto") if isinstance(image_url_dict, dict) else "auto"
                                if detail == "low":
                                    num_tokens += 85
                                else:
                                    try:
                                        import base64
                                        import io
                                        from PIL import Image
                                        if url.startswith("data:image"):
                                            b64_str = url.split(",")[1]
                                            img_data = base64.b64decode(b64_str)
                                            img = Image.open(io.BytesIO(img_data))
                                            w, h = img.size
                                            if max(w, h) > 2048:
                                                scale = 2048.0 / max(w, h)
                                                w, h = int(w * scale), int(h * scale)
                                            if min(w, h) > 768:
                                                scale = 768.0 / min(w, h)
                                                w, h = int(w * scale), int(h * scale)
                                            tiles_w = (w + 511) // 512
                                            tiles_h = (h + 511) // 512
                                            num_tokens += 85 + 170 * (tiles_w * tiles_h)
                                        else:
                                            num_tokens += 85 + 170 * 4 # rough fallback for high detail
                                    except Exception:
                                        num_tokens += 85 + 170 * 4

            # Handle unformatted session messages just in case
            if "images" in message and isinstance(message["images"], list):
                for img_data_str in message["images"]:
                    try:
                        import base64
                        import io
                        from PIL import Image
                        img_data = base64.b64decode(img_data_str)
                        im = Image.open(io.BytesIO(img_data))
                        w, h = im.size
                        if max(w, h) > 2048:
                            scale = 2048.0 / max(w, h)
                            w, h = int(w * scale), int(h * scale)
                        if min(w, h) > 768:
                            scale = 768.0 / min(w, h)
                            w, h = int(w * scale), int(h * scale)
                        tiles_w = (w + 511) // 512
                        tiles_h = (h + 511) // 512
                        num_tokens += 85 + 170 * (tiles_w * tiles_h)
                    except Exception:
                        num_tokens += 85 + 170 * 4

            if "role" in message:
                num_tokens += len(encoding.encode(message["role"]))
                
        num_tokens += 3  # <|start|>assistant\n prime
        return num_tokens

    def _fast_fallback_text_count(self, messages: list) -> int:
        text_len = 0
        for msg in messages:
            if isinstance(msg.get("content"), str):
                text_len += len(msg["content"])
            elif isinstance(msg.get("content"), list):
                for item in msg["content"]:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text_len += len(item.get("text", ""))
                    elif isinstance(item, dict) and item.get("type") in ("image_url", "image"):
                        text_len += 4000
            if "images" in msg and isinstance(msg["images"], list):
                text_len += len(msg["images"]) * 4000
        return text_len // 4

    def is_max_tokens_exceeded(self, messages: list, max_tokens: int = None) -> bool:
        limit = max_tokens if max_tokens is not None else self.max_tokens
        return self.count_tokens(messages) >= limit


class LMMEngineAnthropic(LMMEngine):
    def __init__(
        self,
        base_url=None,
        api_key=None,
        model=None,
        thinking=False,
        temperature=None,
        max_tokens=None,
        timeout=600.0,
        **kwargs,
    ):
        assert model is not None, "model must be provided"
        self.model = model
        self.thinking = thinking
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if self.api_key is None:
            raise ValueError(
                "An API Key needs to be provided in either the api_key parameter or as an environment variable named ANTHROPIC_API_KEY"
            )
        self.temperature = temperature
        self.base_url=base_url
        self.llm_client = Anthropic(api_key=self.api_key, base_url=self.base_url)
        super().__init__(max_tokens=max_tokens, timeout=timeout)
        
        if self.max_tokens is None:
            if "sonnet" in self.model or "opus" in self.model or "haiku" in self.model:
                self.max_tokens = 200000
            else:
                self.max_tokens = 200000

    @backoff.on_exception(
        backoff.expo, (APIConnectionError, APIError, RateLimitError), max_time=60
    )
    def generate(self, messages, temperature=0.0, max_new_tokens=None, **kwargs):
        # Use the instance temperature if not specified in the call
        temp = self.temperature if temperature is None else temperature
        
        usage = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "reasoning_tokens": 0,
        }

        if self.thinking:
            full_response = self.llm_client.messages.create(
                system=messages[0]["content"][0]["text"],
                model=self.model,
                messages=messages[1:],
                max_tokens=8192,
                thinking={"type": "enabled", "budget_tokens": 4096},
                timeout=self.timeout,
                **kwargs,
            )

            if hasattr(full_response, "usage") and full_response.usage:
                usage["input_tokens"] = full_response.usage.input_tokens
                usage["output_tokens"] = full_response.usage.output_tokens
                
                if hasattr(full_response.usage, "cache_creation_input_tokens"):
                    usage["cache_creation_input_tokens"] = full_response.usage.cache_creation_input_tokens
                if hasattr(full_response.usage, "cache_read_input_tokens"):
                    usage["cached_input_tokens"] = full_response.usage.cache_read_input_tokens
                if hasattr(full_response.usage, "thinking_tokens"):
                     usage["reasoning_tokens"] = full_response.usage.thinking_tokens
            
            content = ""
            thoughts = ""
            for block in full_response.content:
                 if block.type == 'text':
                     content = block.text
                 elif block.type == 'thinking':
                     thoughts = block.thinking
            
            logger.info(f"[{self.__class__.__name__}] answer: {content}")
            if thoughts:
                logger.info(f"[{self.__class__.__name__}] thoughts: {thoughts}")
            logger.info(f"[{self.__class__.__name__}] usage: {usage}")

            return content, thoughts, usage
            
        response = self.llm_client.messages.create(
            system=messages[0]["content"][0]["text"],
            model=self.model,
            messages=messages[1:],
            max_tokens=max_new_tokens if max_new_tokens else 4096,
            temperature=temp,
            timeout=self.timeout,
            **kwargs,
        )

        if hasattr(response, "usage") and response.usage:
            usage["input_tokens"] = response.usage.input_tokens
            usage["output_tokens"] = response.usage.output_tokens

            if hasattr(response.usage, "cache_creation_input_tokens"):
                usage["cache_creation_input_tokens"] = response.usage.cache_creation_input_tokens
            if hasattr(response.usage, "cache_read_input_tokens"):
                usage["cached_input_tokens"] = response.usage.cache_read_input_tokens
            if hasattr(response.usage, "thinking_tokens"):
                    usage["reasoning_tokens"] = response.usage.thinking_tokens
        
        full_content = ""
        for block in response.content:
            if hasattr(block, "text"):
                full_content = block.text
                break
            elif block.type == "text":
                full_content = block.text
                break
        
        answer, thoughts = self.split_thinking_response(full_content)
        
        if thoughts:
            logger.info(f"[{self.__class__.__name__}] thoughts: {thoughts}")
        logger.info(f"[{self.__class__.__name__}] answer: {answer}")
        logger.info(f"[{self.__class__.__name__}] usage: {usage}")
        
        return answer, thoughts, usage

    @backoff.on_exception(
        backoff.expo, (APIConnectionError, APIError, RateLimitError), max_time=60
    )
    # Compatible with Claude-3.7 Sonnet thinking mode
    def generate_with_thinking(
        self, messages, temperature=0.0, max_new_tokens=None, **kwargs
    ):
        """Generate the next message based on previous messages, and keeps the thinking tokens"""
        full_response = self.llm_client.messages.create(
            system=messages[0]["content"][0]["text"],
            model=self.model,
            messages=messages[1:],
            max_tokens=8192,
            thinking={"type": "enabled", "budget_tokens": 4096},
            timeout=self.timeout,
            **kwargs,
        )
        
        usage = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "reasoning_tokens": 0,
        }

        if hasattr(full_response, "usage") and full_response.usage:
            usage["input_tokens"] = full_response.usage.input_tokens
            usage["output_tokens"] = full_response.usage.output_tokens
            
            if hasattr(full_response.usage, "cache_creation_input_tokens"):
                usage["cache_creation_input_tokens"] = full_response.usage.cache_creation_input_tokens
            if hasattr(full_response.usage, "cache_read_input_tokens"):
                usage["cached_input_tokens"] = full_response.usage.cache_read_input_tokens
            if hasattr(full_response.usage, "thinking_tokens"):
                    usage["reasoning_tokens"] = full_response.usage.thinking_tokens
        
        thoughts = ""
        answer = ""
        for block in full_response.content:
            if hasattr(block, "thinking") and not thoughts:
                thoughts = block.thinking
            elif hasattr(block, "text") and not answer:
                answer = block.text
        
        if thoughts:
            logger.info(f"[{self.__class__.__name__}] thoughts: {thoughts}")
        logger.info(f"[{self.__class__.__name__}] answer: {answer}")
        logger.info(f"[{self.__class__.__name__}] usage: {usage}")
        
        return answer, thoughts, usage

    def count_tokens(self, messages: list) -> int:
        system_msg = ""
        api_messages = messages
        if len(messages) > 0 and isinstance(messages[0], dict) and "content" in messages[0]:
            content = messages[0]["content"]
            if isinstance(content, list) and len(content) > 0 and "text" in content[0]:
                system_msg = content[0]["text"]
                api_messages = messages[1:]
            elif isinstance(content, str) and messages[0].get("role") == "system":
                system_msg = content
                api_messages = messages[1:]

        return self._fast_fallback_anthropic(messages)
            
    def _fast_fallback_anthropic(self, messages: list) -> int:
        text_len = 0
        for msg in messages:
            if isinstance(msg.get("content"), str):
                text_len += len(msg["content"])
            elif isinstance(msg.get("content"), list):
                for item in msg["content"]:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text_len += len(item.get("text", ""))
                    elif isinstance(item, dict) and item.get("type") in ("image_url", "image"):
                        text_len += 4000 # Rough token estimation fallback 1000 * 4 = 4000 chars
            if "images" in msg and isinstance(msg["images"], list):
                text_len += len(msg["images"]) * 4000       
        return text_len // 4

    def is_max_tokens_exceeded(self, messages: list, max_tokens: int = None) -> bool:
        limit = max_tokens if max_tokens is not None else self.max_tokens
        return self.count_tokens(messages) >= limit


class LMMEngineGemini(LMMEngine):
    def __init__(
        self,
        base_url=None,
        api_key=None,
        model=None,
        rate_limit=-1,
        temperature=None,
        max_tokens=None,
        timeout=600.0,
        **kwargs,
    ):
        assert model is not None, "model must be provided"
        self.model = model
        self.base_url = base_url or os.getenv("GEMINI_ENDPOINT_URL")
        if self.base_url is None:
            raise ValueError(
                "An endpoint URL needs to be provided in either the endpoint_url parameter or as an environment variable named GEMINI_ENDPOINT_URL"
            )
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if self.api_key is None:
            raise ValueError(
                "An API Key needs to be provided in either the api_key parameter or as an environment variable named GEMINI_API_KEY"
            )
        self.request_interval = 0 if rate_limit == -1 else 60.0 / rate_limit
        self.temperature = temperature
        self.llm_client = OpenAI(base_url=self.base_url, api_key=self.api_key)
        super().__init__(max_tokens=max_tokens, timeout=timeout)
        
        if self.max_tokens is None:
            if self.model.startswith("gemini-3.1-pro"):
                self.max_tokens = 1048576
            elif "gemini-1.5-pro" in self.model:
                self.max_tokens = 2000000
            elif "gemini-1.5-flash" in self.model:
                self.max_tokens = 1000000
            elif "gemini-2.0" in self.model:
                 self.max_tokens = 1000000
            else:
                self.max_tokens = 32000

    @backoff.on_exception(
        backoff.expo, (APIConnectionError, APIError, RateLimitError), max_time=60
    )
    def generate(self, messages, temperature=0.0, max_new_tokens=None, **kwargs):
        # Use the temperature passed to generate, otherwise use the instance's temperature, otherwise default to 0.0
        temp = self.temperature if temperature is None else temperature
        response = self.llm_client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=max_new_tokens if max_new_tokens else 4096,
            temperature=temp,
            timeout=self.timeout,
            **kwargs,
        )
        
        usage = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "reasoning_tokens": 0,
        }

        if hasattr(response, "usage") and response.usage:
            usage["input_tokens"] = response.usage.prompt_tokens
            usage["output_tokens"] = response.usage.completion_tokens
            
        full_content = response.choices[0].message.content
        answer, thoughts = self.split_thinking_response(full_content)
        
        if thoughts:
            logger.info(f"[{self.__class__.__name__}] thoughts: {thoughts}")
        logger.info(f"[{self.__class__.__name__}] answer: {answer}")
        logger.info(f"[{self.__class__.__name__}] usage: {usage}")
        
        return answer, thoughts, usage
    
    @backoff.on_exception(
        backoff.expo, (APIConnectionError, APIError, RateLimitError), max_time=60
    )
    def generate_with_thinking(
        self, messages, temperature=0.0, max_new_tokens=None, **kwargs
    ):
        """Generate with thinking support, reusing standard generate logic for Gemini as split_thinking_response handles format"""
        return self.generate(messages, temperature, max_new_tokens, **kwargs)

    def count_tokens(self, messages: list) -> int:
        # Gemini does not natively support an OpenAI compatible count_tokens API endpoint in the python SDK.
        try:
            import tiktoken
            encoding = tiktoken.get_encoding("cl100k_base")
        except ImportError:
            return len(str(messages)) // 4

        num_tokens = 0
        for message in messages:
            num_tokens += 3  # Start of message prime
            if "content" in message:
                content = message["content"]
                if isinstance(content, str):
                    num_tokens += len(encoding.encode(content))
                elif isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict):
                            if item.get("type") == "text":
                                num_tokens += len(encoding.encode(item.get("text", "")))
                            elif item.get("type") == "image_url":
                                num_tokens += 258  # Google Gemini token approximation for images
            # Handle unformatted session messages just in case
            if "images" in message and isinstance(message["images"], list):
                num_tokens += len(message["images"]) * 258

            if "role" in message:
                num_tokens += len(encoding.encode(message["role"]))
        num_tokens += 3
        return num_tokens

    def is_max_tokens_exceeded(self, messages: list, max_tokens: int = None) -> bool:
        limit = max_tokens if max_tokens is not None else self.max_tokens
        return self.count_tokens(messages) >= limit