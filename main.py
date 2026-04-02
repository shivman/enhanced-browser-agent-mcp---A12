from utils.utils import log_step, log_error
import asyncio
import yaml
from dotenv import load_dotenv
from mcp_servers.multiMCP import MultiMCP
from agent.agent_loop3 import AgentLoop

BANNER = """
──────────────────────────────────────────────────────
🔸  Agentic Query Assistant  🔸
Type your question and press Enter.
Type 'exit' or 'quit' to leave.
──────────────────────────────────────────────────────
"""


async def interactive() -> None:
    log_step(BANNER, symbol="")
    log_step("Loading MCP Servers...", symbol="📥")

    with open("config/mcp_server_config.yaml", "r") as f:
        profile = yaml.safe_load(f)
        configs = list(profile.get("mcp_servers", []))

    multi_mcp = MultiMCP(server_configs=configs)
    await multi_mcp.initialize()

    loop = AgentLoop(
        perception_prompt="prompts/perception_prompt.txt",
        decision_prompt="prompts/decision_prompt.txt",
        summarizer_prompt="prompts/summarizer_prompt.txt",
        browser_prompt="prompts/browser_prompt.txt",
        multi_mcp=multi_mcp,
        strategy="exploratory",
    )

    conversation_history = []

    try:
        while True:
            print("\n\n")
            query = input("📝  You: ").strip()
            if query.lower() in {"exit", "quit"}:
                log_step("Goodbye!", symbol="👋")
                break

            context_prefix = ""
            for idx, (q, r) in enumerate(conversation_history, start=1):
                context_prefix += f"Query {idx}: {q}\nResponse {idx}: {r}\n"

            full_query = context_prefix + f"Query {len(conversation_history) + 1}: {query}"

            try:
                response = await loop.run(full_query)
                conversation_history.append((query, response.strip()))
                if response and str(response).strip():
                    print("\n── Assistant ──\n")
                    print(response.strip())
                    print()
                log_step("Agent Resting now", symbol="😴")
            except Exception as e:
                if "Unknown SSE event" not in str(e):
                    log_error("Agent failed", e)

            follow = input("Continue? (press Enter) or type 'exit': ").strip()
            if follow.lower() in {"exit", "quit"}:
                log_step("Goodbye!", symbol="👋")
                break
    finally:
        try:
            await multi_mcp.shutdown()
        except Exception as e:
            log_error("Ignoring shutdown error", e)


def _run_main() -> None:
    load_dotenv()
    loop = asyncio.new_event_loop()

    def _exception_handler(_loop, context):
        msg = str(context.get("exception") or context.get("message") or "")
        low = msg.lower()
        if any(x in low for x in ("cancel scope", "generator didn't stop", "async_generator_athrow")):
            return
        _loop.default_exception_handler(context)

    loop.set_exception_handler(_exception_handler)
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(interactive())
    finally:
        try:
            loop.stop()
        except Exception:
            pass
        loop.close()


if __name__ == "__main__":
    _run_main()
