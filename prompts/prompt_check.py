"""Quick prompt smoke test using OpenAI-compatible providers (no Gemini)."""
import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from agent.model_manager import ModelManager

load_dotenv()

decision_1 = """
{
  "plan_mode": "initial",
  "planning_strategy": "conservative"
  "original_query": "Find number of BHK variants available in DLF Camelia from local sources.",
  "perception": {
  "entities": ["DLF Camelia", "BHK variants", "local sources"],
  "result_requirement": "Numerical count of distinct BHK configurations in DLF Camelia, based on local data.",
  "original_goal_achieved": false,
  "reasoning": "The query asks for a specific numerical answer derived from local sources about the property configurations in DLF Camelia. This requires accessing and processing local real estate information, which is not immediately available.",
  "local_goal_achieved": false,
  "local_reasoning": "This is the initial query interpretation. No specific actions or data retrieval has occurred yet."
}
}"""

with open(Path(__file__).parent / "decision_prompt.txt", "r", encoding="utf-8") as f:
    content = f.read()

prompt = content + decision_1


async def main():
    mm = ModelManager()
    out = await mm.generate_text(prompt)
    print(out[:4000])


if __name__ == "__main__":
    asyncio.run(main())
