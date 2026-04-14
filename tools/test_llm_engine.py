import argparse
import logging
import os
import sys

# Add the project root to sys.path to allow imports from agent_core
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_core.lmms.engines import LMMEngineOpenAI, LMMEngineAnthropic, LMMEngineGemini

def main():
    parser = argparse.ArgumentParser(description="Test LLM Engine functionality")
    parser.add_argument("--model_provider", type=str, required=True, choices=["openai", "anthropic", "gemini"], help="LLM provider")
    parser.add_argument("--model", type=str, required=True, help="Model name")
    parser.add_argument("--model_url", type=str, required=True, help="API base URL")
    parser.add_argument("--model_api_key", type=str, required=True, help="API key")
    parser.add_argument("--thinking", action="store_true", default=False, help="Enable thinking mode")
    
    args = parser.parse_args()

    # Configure logging
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    logger = logging.getLogger("test_llm_engine")

    logger.info(f"Testing model: {args.model} via provider: {args.model_provider}")
    logger.info(f"URL: {args.model_url}")
    logger.info(f"Thinking enabled: {args.thinking}")

    # Initialize the engine
    try:
        if args.model_provider == "openai":
            engine = LMMEngineOpenAI(
                base_url=args.model_url,
                api_key=args.model_api_key,
                model=args.model
            )
        elif args.model_provider == "anthropic":
            engine = LMMEngineAnthropic(
                base_url=args.model_url,
                api_key=args.model_api_key,
                model=args.model,
                thinking=args.thinking
            )
        elif args.model_provider == "gemini":
            # LMMEngineGemini expects base_url or GEMINI_ENDPOINT_URL
            engine = LMMEngineGemini(
                base_url=args.model_url,
                api_key=args.model_api_key,
                model=args.model
            )
        else:
            logger.error(f"Unsupported provider: {args.model_provider}")
            return

        # Prepare a simple message
        # The generate methods expect a list of messages
        # For Anthropic, it uses messages[0] as system prompt if formatted correctly, or just messages[1:]
        # Let's use a standard format: [{"role": "system", "content": [{"type": "text", "text": "You are a helpful assistant."}]}, {"role": "user", "content": [{"type": "text", "text": "Hello, who are you? Please reply in one short sentence."}]}]
        # Wait, the engine's generate methods have different expectations for message structure in some cases (like Anthropic's system message)
        
        test_messages = [
            {
                "role": "system", 
                "content": [{"type": "text", "text": "You are a helpful assistant."}]
            },
            {
                "role": "user", 
                "content": [{"type": "text", "text": "Hello, who are you? Please reply in one short sentence."}]
            }
        ]

        logger.info("Sending request...")
        
        if args.thinking and hasattr(engine, "generate_with_thinking"):
            answer, thoughts, usage = engine.generate_with_thinking(test_messages)
        else:
            answer, thoughts, usage = engine.generate(test_messages)

        print("\n" + "="*50)
        print(f"MODEL RESPONSE:")
        print("-" * 20)
        if thoughts:
            print(f"THOUGHTS:\n{thoughts}\n")
            print("-" * 20)
        print(f"ANSWER:\n{answer}")
        print("-" * 20)
        print(f"USAGE: {usage}")
        print("="*50 + "\n")

    except Exception as e:
        logger.exception(f"An error occurred during testing: {e}")

if __name__ == "__main__":
    main()
