"""Reusable structured-output client for OpenAI Agents SDK providers."""
import asyncio


class LLMClient:
    """Run a typed Agents SDK task against an explicitly configured provider."""

    def __init__(self, *, model: str, api_key: str, base_url: str = "", timeout: float = 600):
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.base_url = base_url or "https://api.openai.com/v1"

    def run_structured(self, *, name: str, instructions: str, output_type, prompt: str = "", input_content=None):
        """Run one structured-output task synchronously using an isolated event loop."""
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY not configured")

        from agents import Agent, OpenAIProvider, RunConfig, Runner, set_tracing_disabled
        from openai import AsyncOpenAI

        set_tracing_disabled(True)

        async def run():
            async with AsyncOpenAI(api_key=self.api_key, base_url=self.base_url, timeout=self.timeout) as client:
                provider = OpenAIProvider(openai_client=client)
                agent = Agent(model=self.model, name=name, instructions=instructions, output_type=output_type)
                run_input = [{"role": "user", "content": input_content}] if input_content else (prompt or "请按要求完成任务。")
                try:
                    result = await Runner.run(
                        agent,
                        input=run_input,
                        run_config=RunConfig(model_provider=provider),
                    )
                    return result.final_output
                finally:
                    await provider.aclose()

        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(run())
        finally:
            loop.close()
