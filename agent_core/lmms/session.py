import io
import base64
import time
import logging
import numpy as np
from PIL import Image
from typing import List, Dict, Any, Union, Optional, Tuple
from agent_core.lmms.engines import (
    LMMEngineOpenAI,
    LMMEngineAnthropic,
    LMMEngineGemini,
)
from agent_core.observer.runtime import RuntimeInfo

logger = logging.getLogger(__name__)

class LMMSession:
    def __init__(self, name: str = 'default', engine_params: dict = None, system_prompt: str = None, num_images: int = 2, num_thoughts: int = -1, compress_images: bool = True):
        """
        Initialize the LMMSession.

        Args:
            name (str): The name of the session. Defaults to 'default'.
            engine_params (dict): Parameters for initializing the LMM engine (e.g., engine_type, api_key, model).
            system_prompt (str): The system prompt to initialize the session with.
            num_images (int, optional): Number of recent messages to retain images for. Defaults to 2.
            num_thoughts (int, optional): Number of recent messages to retain thoughts for. Defaults to -1 (keep all).
            compress_images (bool, optional): Whether to compress images to JPEG and resize them before sending to LMM. Defaults to False.
        
        Raises:
            ValueError: If engine_params is not provided or engine_type is not supported.
        """
        self.name = name
        self.num_images = num_images
        self.num_thoughts = num_thoughts
        self.compress_images = compress_images
        self.engine = None
        if engine_params is not None:
            engine_type = engine_params.get("engine_type")
            if engine_type == "openai":
                self.engine = LMMEngineOpenAI(**engine_params)
            elif engine_type == "anthropic":
                self.engine = LMMEngineAnthropic(**engine_params)
            elif engine_type == "gemini":
                self.engine = LMMEngineGemini(**engine_params)
            else:
                raise ValueError(f"engine_type '{engine_type}' is not supported")
        else:
            raise ValueError("engine_params must be provided")

        self.messages: List[Dict[str, Any]] = []
        self.system_prompt = system_prompt
        self.usage = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "reasoning_tokens": 0,
        } # Accumulated usage
        
        if self.system_prompt:
            self.set_system_prompt(self.system_prompt)
        else:
            # Default system prompt if not provided, though source checked if system_prompt was passed
             self.set_system_prompt("You are a helpful assistant.")

    def encode_image(self, image_content: Union[str, bytes, np.ndarray], compress: bool = False, max_dimension: int = 2048, jpeg_quality: int = 85) -> str:
        """
        Encode image content to a base64 string.

        Args:
            image_content (Union[str, bytes, np.ndarray]): The image content to encode. 
                Can be a file path (str), raw bytes (bytes), or a numpy array (np.ndarray).
            compress (bool): Whether to compress the image before encoding. Defaults to False.
            max_dimension (int): Max dimension for resizing when compressing.
            jpeg_quality (int): Quality of JPEG compression.

        Returns:
            str: The base64 encoded string of the image.
        """
        if compress:
            try:
                if isinstance(image_content, str):
                    img = Image.open(image_content)
                elif isinstance(image_content, np.ndarray):
                    img = Image.fromarray(image_content)
                else:
                    img = Image.open(io.BytesIO(image_content))

                if max(img.size) > max_dimension:
                    img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
                
                if img.mode != 'RGB':
                    img = img.convert('RGB')

                buffered = io.BytesIO()
                img.save(buffered, format="JPEG", quality=jpeg_quality)
                return base64.b64encode(buffered.getvalue()).decode("utf-8")
            except Exception as e:
                logger.error(f"Failed to compress image: {e}. Falling back to uncompressed encoding.")

        if isinstance(image_content, str):
            # Assume it's a file path
            with open(image_content, "rb") as image_file:
                return base64.b64encode(image_file.read()).decode("utf-8")
        elif isinstance(image_content, np.ndarray):
             # Handle numpy array - simple base64 encode of buffer for now as per source implication
            return base64.b64encode(image_content).decode("utf-8")
        else:
            return base64.b64encode(image_content).decode("utf-8")

    def reset(self, clear_usage: bool = False):
        """
        Reset the session state.

        Clears the message history, re-initializes with the system prompt, and resets usage statistics if requested.
        
        Args:
            clear_usage (bool): Whether to clear the usage statistics. Defaults to False.
        """
        self.messages = [
            {
                "role": "system",
                "content": self.system_prompt,
                "images": [],
                "image_sources": [],
                "thoughts": "",
            }
        ]
        if clear_usage:
            self.usage = {
                "input_tokens": 0,
                "output_tokens": 0,
                "cached_input_tokens": 0,
                "cache_creation_input_tokens": 0,
                "reasoning_tokens": 0,
            }


    def set_system_prompt(self, system_prompt: str):
        """
        Set or update the system prompt for the session.

        If a system prompt already exists (as the first message), it replaces it.
        Otherwise, it adds the system prompt as the first message.

        Args:
            system_prompt (str): The text of the system prompt.
        """
        self.system_prompt = system_prompt
        if len(self.messages) > 0:
            self.messages[0] = {
                "role": "system",
                "content": self.system_prompt,
                "images": [],
                "image_sources": [],
                "thoughts": "",
            }
        else:
            self.messages.append(
                {
                    "role": "system",
                    "content": self.system_prompt,
                    "images": [],
                    "image_sources": [],
                    "thoughts": "",
                }
            )

    def remove_message_at(self, index: int):
        """
        Remove a message at a given index.

        Args:
            index (int): The index of the message to remove.
        """
        if index < len(self.messages):
            self.messages.pop(index)

    def replace_message_at(
        self, index: int, text_content: str, image_content: Any = None, image_detail: str = "high"
    ):
        """
        Replace a message at a given index with new content.

        Args:
            index (int): The index of the message to replace.
            text_content (str): The new text content for the message.
            image_content (Any, optional): The new image content (path, bytes, or array). Defaults to None.
            image_detail (str, optional): The detail level for the image (e.g., 'high', 'low'). Defaults to "high".
        """
        if index < len(self.messages):
            role = self.messages[index]["role"]
            
            # Eagerly encode images
            encoded_images = []
            original_images = []
            if image_content:
                 if isinstance(image_content, list):
                     original_images = image_content
                     for img in image_content:
                         encoded_images.append(self.encode_image(img, compress=self.compress_images))
                 else:
                     original_images = [image_content]
                     encoded_images.append(self.encode_image(image_content, compress=self.compress_images))

            self.messages[index] = {
                "role": role,
                "content": text_content,
                "images": encoded_images,
                "image_sources": original_images, # Preserve original sources
                "thoughts": "", # Reset thoughts on replace
                "image_detail": image_detail,
                "put_text_last": False, # Default to False as it's not in signature
            }

    def create_message(
        self,
        text_content: str,
        image_content: Any = None,
        role: str = None,
        image_detail: str = "high",
        put_text_last: bool = False,
        thoughts: str = "",
    ) -> Dict[str, Any]:
        """
        Create a new message dictionary without adding it to the session history.

        Args:
            text_content (str): The text content of the message.
            image_content (Any, optional): The image content to include. Defaults to None.
            role (str, optional): The role of the message sender (e.g., 'user', 'assistant'). 
                If None, infers the role based on the last message.
            image_detail (str, optional): The detail level for the image. Defaults to "high".
            put_text_last (bool, optional): If True, places text content after image content 
                (relevant for some models). Defaults to False.
            thoughts (str, optional): The thinking process content, if available. Defaults to "".

        Returns:
            Dict[str, Any]: The created message dictionary.
        """
        
        if role is None:
             if self.messages and self.messages[-1]["role"] == "system":
                 role = "user"
             elif self.messages and self.messages[-1]["role"] == "user":
                 role = "assistant"
             elif self.messages and self.messages[-1]["role"] == "assistant":
                 role = "user"
             else:
                 role = "user"

        # Eagerly encode images
        encoded_images = []
        original_images = []
        if image_content:
             if isinstance(image_content, list):
                 original_images = image_content
                 for img in image_content:
                     encoded_images.append(self.encode_image(img, compress=self.compress_images))
             else:
                 original_images = [image_content]
                 encoded_images.append(self.encode_image(image_content, compress=self.compress_images))

        # Lazy storage: Store raw data
        message = {
            "role": role,
            "content": text_content,
            "images": encoded_images,
            "image_sources": original_images,
            "thoughts": thoughts,
            "image_detail": image_detail,
            "put_text_last": put_text_last,
        }
        
        return message

    def add_message(
        self,
        text_content: str,
        image_content: Any = None,
        role: str = None,
        image_detail: str = "high",
        put_text_last: bool = False,
        thoughts: str = "",
    ):
        """
        Add a new message to the list of messages.

        Args:
            text_content (str): The text content of the message.
            image_content (Any, optional): The image content to include. Defaults to None.
            role (str, optional): The role of the message sender (e.g., 'user', 'assistant'). 
                If None, infers the role based on the last message.
            image_detail (str, optional): The detail level for the image. Defaults to "high".
            put_text_last (bool, optional): If True, places text content after image content 
                (relevant for some models). Defaults to False.
            thoughts (str, optional): The thinking process content, if available. Defaults to "".

        Raises:
            ValueError: If the engine type is not supported.
        """
        
        message = self.create_message(
            text_content=text_content,
            image_content=image_content,
            role=role,
            image_detail=image_detail,
            put_text_last=put_text_last,
            thoughts=thoughts,
        )
        self.messages.append(message)
    
    def _format_messages(self, messages: List[Dict]) -> Tuple[List[Dict], List[Dict], int]:
        """
        Format lazy messages into engine-specific format, applying history cutoff.
        Returns:
            Tuple[List[Dict], List[Dict], int]: (Engine format messages, Logging format messages, Start index offset)
        """
        # Identify indices of non-system messages
        non_system_indices = [i for i, m in enumerate(messages) if m["role"] != "system"]
        
        # Determine which messages should keep images
        keep_images_indices = set()
        if self.num_images > 0:
            keep_images_indices = set(non_system_indices[-self.num_images:])
        elif self.num_images == 0:
            keep_images_indices = set()
        else:
             # -1 or negative means keep all
             keep_images_indices = set(non_system_indices)

        # Determine which messages should keep thoughts
        keep_thoughts_indices = set()
        if self.num_thoughts > 0:
            keep_thoughts_indices = set(non_system_indices[-self.num_thoughts:])
        elif self.num_thoughts == 0:
            keep_thoughts_indices = set()
        else:
            # -1 means keep all
            keep_thoughts_indices = set(non_system_indices)

        formatted_messages = []
        log_messages = []
        for i, msg in enumerate(messages):
            role = msg["role"]
            content = msg["content"]
            thoughts = msg.get("thoughts", "")
            images = msg.get("images", [])
            image_sources = msg.get("image_sources", [])
            
            # Apply cutoff
            should_keep_images = i in keep_images_indices
            should_keep_thoughts = i in keep_thoughts_indices
            
            # Combine thoughts and content if thinking is present
            full_text = content
            log_full_text = content
            if thoughts and role == "assistant":
                if should_keep_thoughts:
                    full_text = f"<thoughts>{thoughts}</thoughts>\n<answer>{content}</answer>"
                # For logging, let's always keep thoughts so the log shows them
                log_full_text = f"<thoughts>{thoughts}</thoughts>\n<answer>{content}</answer>"
            # If we don't keep thoughts, we just use content (thoughts stripped implicitly by not adding them)

            # OpenAI / Gemini Format
            if isinstance(self.engine, (LMMEngineOpenAI, LMMEngineGemini)):
                # Get parameters
                image_detail = msg.get("image_detail", "high")
                put_text_last = msg.get("put_text_last", False)
                
                text_content_item = {"type": "text", "text": full_text}
                log_text_content_item = {"type": "text", "text": log_full_text}
                image_content_items = []
                log_image_content_items = []

                # Check if images list is not empty and we should keep them
                if (images or image_sources):
                    for img_src in (image_sources if image_sources else images):
                        log_image_content_items.append({
                            "type": "image_url",
                            "image_url": {
                                "url": str(img_src),
                                "detail": image_detail
                            }
                        })

                    if should_keep_images:
                        for img in images:
                            url = f"data:image/png;base64,{img}"
                            image_content_items.append({
                                "type": "image_url",
                                "image_url": {
                                    "url": url,
                                    "detail": image_detail
                                }
                            })
                
                # Assemble content list based on put_text_last
                if put_text_last:
                    final_content = image_content_items + [text_content_item]
                    log_content = log_image_content_items + [log_text_content_item]
                else:
                    final_content = [text_content_item] + image_content_items
                    log_content = [log_text_content_item] + log_image_content_items

                formatted_msg = {
                    "role": role,
                    "content": final_content,
                }
                log_msg = {
                    "role": role,
                    "content": log_content,
                }
                formatted_messages.append(formatted_msg)
                log_messages.append(log_msg)

            # Anthropic Format
            elif isinstance(self.engine, LMMEngineAnthropic):
                # Anthropic doesn't support 'detail' param in same way, usually just base64.
                # But it DOES care about text/image order.
                put_text_last = msg.get("put_text_last", False)
                
                text_content_item = {"type": "text", "text": full_text}
                log_text_content_item = {"type": "text", "text": log_full_text}
                image_content_items = []
                log_image_content_items = []

                 # Check if images list is not empty and we should keep them
                if (images or image_sources):
                    for img_src in (image_sources if image_sources else images):
                        log_image_content_items.append({
                            "type": "image",
                            "source": {
                                "type": "path",
                                "data": str(img_src)
                            }
                        })
                        
                    if should_keep_images:
                        for img in images:
                            # Determine media_type based on whether JPEG compression was used
                            media_type = "image/jpeg" if self.compress_images else "image/png"
                            source = {
                                "type": "base64",
                                "media_type": media_type,
                                "data": img
                            }
                            
                            image_content_items.append({
                                "type": "image",
                                "source": source
                            })
                
                if put_text_last:
                    final_content = image_content_items + [text_content_item]
                    log_content = log_image_content_items + [log_text_content_item]
                else:
                    final_content = [text_content_item] + image_content_items
                    log_content = [log_text_content_item] + log_image_content_items

                formatted_msg = {
                    "role": role,
                    "content": final_content,
                }
                log_msg = {
                    "role": role,
                    "content": log_content,
                }
                formatted_messages.append(formatted_msg)
                log_messages.append(log_msg)
                
            else:
                 # Fallback/Default
                 formatted_msg = {"role": role, "content": full_text}
                 log_msg = {"role": role, "content": log_full_text}
                 formatted_messages.append(formatted_msg)
                 log_messages.append(log_msg)

        # Drop oldest non-system messages until within max_tokens
        start_index = 0
        if self.engine:
            while len(formatted_messages) > 1 and self.engine.is_max_tokens_exceeded(formatted_messages):
                # Find first non-system message index
                drop_idx = -1
                for idx, m in enumerate(formatted_messages):
                    if m["role"] != "system":
                        drop_idx = idx
                        break
                
                if drop_idx != -1:
                    formatted_messages.pop(drop_idx)
                    log_messages.pop(drop_idx)
                    start_index += 1
                    logger.warning(f"Max token limit exceeded! Dropped oldest non-system message. (Total dropped: {start_index})")
                else:
                    break # Only system messages left (edge case)

        return formatted_messages, log_messages, start_index

    def get_response(
        self,
        runtime_info: RuntimeInfo,
        temp_messages: List[Dict] = None,
        temperature: float = 0.0,
        max_new_tokens: int = None,
        use_thinking: bool = False,
        **kwargs,
    ):
        """
        Generate the next response based on previous messages.

        Args:
            runtime_info (RuntimeInfo): Runtime information object.
            temp_messages (List[Dict], optional): A list of temporary message dictionaries to append 
                for this response without adding them to the session history.
            temperature (float, optional): Sampling temperature. Defaults to 0.0.
            max_new_tokens (int, optional): Maximum number of tokens to generate.
            use_thinking (bool, optional): Whether to use the engine's thinking/reasoning mode. Defaults to False.
            **kwargs: Additional arguments passed to the engine's generate method.

        Returns:
            Tuple[str, str, dict]: A tuple containing:
                - answer (str): The generated response text.
                - thoughts (str): The thinking process content (if any).
                - usage (dict): Token usage statistics.
        """

        # Combine messages before formatting
        combined_messages = list(self.messages)
        if temp_messages:
            if not isinstance(temp_messages, list):
                logger.error(f"temp_messages must be a list, got {type(temp_messages)}. Ignoring.")
            else:
                combined_messages.extend(temp_messages)

        # Format messages structure for the engine
        engine_messages, prompt_log, start_index = self._format_messages(combined_messages)
        
        # Only log the truncations without permanently dropping them from self.messages
        if start_index > 0:
            logger.info(f"Temporarily dropped {start_index} old messages from this request to fit token limits. Original session history remains intact.")

        answer = ""
        thoughts = ""
        usage = {}
        try:
            start_time = time.time()

            if use_thinking:
                # Generate with thinking
                answer, thoughts, usage = self.engine.generate_with_thinking(
                    engine_messages,
                    temperature=temperature,
                    max_new_tokens=max_new_tokens,
                    **kwargs,
                )
            else:
                # Regular generation
                answer, thoughts, usage = self.engine.generate(
                    engine_messages,
                    temperature=temperature,
                    max_new_tokens=max_new_tokens,
                    **kwargs,
                )
            
            logger.info(f"LLM call took {time.time() - start_time} seconds.")
            
            # Update usage stats
            self.usage["input_tokens"] += usage.get("input_tokens", 0)
            self.usage["output_tokens"] += usage.get("output_tokens", 0)
            self.usage["cached_input_tokens"] += usage.get("cached_input_tokens", 0)
            self.usage["cache_creation_input_tokens"] += usage.get("cache_creation_input_tokens", 0)
            self.usage["reasoning_tokens"] += usage.get("reasoning_tokens", 0)

        except Exception as e:
            answer = f"[Failed to generate response] {str(e)}"
            raise
        finally:
            runtime_info.log_llm_call(
                session_name=self.name,
                model=self.engine.model,
                prompt=prompt_log,
                response=answer,
                response_thinking=thoughts,
                usage=usage,
                use_thinking=use_thinking,
            )

        return answer, thoughts, usage

    def call_lmm(
        self,
        runtime_info: Any,
        temp_messages: List[Dict] = None,
        temperature: float = 0.0,
        max_new_tokens: int = None,
        use_thinking: bool = False,
        **kwargs,
    ):
        """
        Generate the next response based on previous messages.

        Args:
            runtime_info (RuntimeInfo): Runtime information object.
            temp_messages (List[Dict], optional): A list of temporary message dictionaries.
            temperature (float, optional): Sampling temperature. Defaults to 0.0.
            max_new_tokens (int, optional): Maximum number of tokens to generate.
            use_thinking (bool, optional): Whether to use the engine's thinking/reasoning mode. Defaults to False.
            **kwargs: Additional arguments passed to the engine's generate method.

        Returns:
            Tuple[str, str, dict]: A tuple containing:
                - answer (str): The generated response text.
                - thoughts (str): The thinking process content (if any).
                - usage (dict): Token usage statistics.
        """
        max_retries = 3
        
        for i in range(max_retries):
            try:
                self.log_messages(runtime_info=runtime_info, temp_messages=temp_messages)
                answer, thoughts, usage = self.get_response(
                    runtime_info=runtime_info,
                    temp_messages=temp_messages,
                    temperature=temperature,
                    max_new_tokens=max_new_tokens,
                    use_thinking=use_thinking,
                    **kwargs,
                )
                return answer, thoughts, usage
            except Exception as e:
                if i == max_retries - 1:
                    logger.error(f"Failed to generate response after {max_retries} retries: {e}")
                    # Reconstruct prompt log for error logging
                    prompt_log = ""
                    if temp_messages and isinstance(temp_messages, list):
                        prompt_log = "\n\n".join([str(m.get("content", "")) for m in temp_messages])
                    
                    runtime_info.log_llm_call(
                        session_name=self.name,
                        model=self.engine.model,
                        prompt=prompt_log,
                        response="[Failed to generate response] " + str(e),
                        response_thinking="",
                        usage={"input_tokens": 0, "output_tokens": 0},
                        use_thinking=use_thinking,
                    )
                    raise e
                time.sleep(20 * (i + 1))
        
        return "", "", {"input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "cache_creation_input_tokens": 0, "reasoning_tokens": 0}

    def log_messages(self, runtime_info: RuntimeInfo, temp_messages: List[Dict] = None):
        """
        Log the current session messages and any temporary messages, 
        ensuring image data is replaced by paths for readability.
        """
        combined_messages = list(self.messages)
        if temp_messages:
            if not isinstance(temp_messages, list):
                 logger.error(f"temp_messages must be a list, got {type(temp_messages)}. Ignoring.")
            else:
                 combined_messages.extend(temp_messages)
        
        _, history_to_log, _ = self._format_messages(combined_messages)
        
        logger.debug(f"Step {runtime_info.step_num} - [*] Session [{self.name}] Messages: {history_to_log}")

    def get_token_usage(self):
        """
        Get the accumulated token usage statistics.

        Returns:
            dict: A dictionary containing usage stats like input_tokens, output_tokens, etc. keyed by model name.
        """
        model_name = self.engine.model if self.engine and hasattr(self.engine, 'model') else "unknown_model"
        return {model_name: self.usage.copy()}