import os
import json
import uuid
import time
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from typing import Optional

from agent.agentSession import AgentSession, PerceptionSnapshot
from utils.utils import log_step, log_error, log_json_block
from utils.json_parser import parse_llm_json, parse_llm_json_optional, JsonParsingError
from agent.model_manager import ModelManager



class Perception:
    def __init__(self, perception_prompt_path: str, api_key: Optional[str] = None, model: str | None = None):
        self.perception_prompt_path = perception_prompt_path
        self.model = ModelManager()

    async def run(self, p_input: dict, session: Optional[AgentSession] = None) -> dict:
        prompt_template = Path(self.perception_prompt_path).read_text(encoding="utf-8")
        full_prompt = (
            f"{prompt_template.strip()}\n\n"
            "```json\n"
            f"{json.dumps(p_input, indent=2)}\n"
            "```"
        )

        try:
            log_step("[SENDING PROMPT TO PERCEPTION...]", symbol="→")
            time.sleep(2)
            response = await self.model.generate_text(
                prompt=full_prompt
            )
        except Exception as e:
            print(f"🚫 Perception LLM error: {e}")
            return {
                "entities": [],
                "result_requirement": "Unavailable due to LLM error.",
                "original_goal_achieved": False,
                "reasoning": "Text generation failed (check API keys and config/models.json).",
                "local_goal_achieved": False,
                "local_reasoning": "N/A",
                "last_tooluse_summary": "None",
                "solution_summary": f"LLM unavailable: {e}",
                "confidence": "0.0",
                "route": "decision"
            }
            
        log_step("[RECEIVED OUTPUT FROM PERCEPTION...]", symbol="←")

        required_keys = [
            "entities",
            "result_requirement",
            "original_goal_achieved",
            "reasoning",
            "local_goal_achieved",
            "local_reasoning",
            "last_tooluse_summary",
            "solution_summary",
            "confidence",
            "route",
        ]
        defaults_for_missing = {
            "entities": [],
            "result_requirement": "N/A",
            "original_goal_achieved": False,
            "reasoning": "",
            "local_goal_achieved": False,
            "local_reasoning": "",
            "last_tooluse_summary": "None",
            "solution_summary": "Not ready yet",
            "confidence": "0.0",
            "route": "decision",
        }

        try:
            try:
                output = parse_llm_json(response, required_keys=required_keys)
            except JsonParsingError:
                partial = parse_llm_json_optional(response)
                if not isinstance(partial, dict):
                    raise JsonParsingError("Could not parse JSON object from model output")
                output = dict(partial)
                for k in required_keys:
                    if k not in output:
                        output[k] = defaults_for_missing[k]
                if output.get("route") == "summarize" and "instruction_to_summarize" not in output:
                    output["instruction_to_summarize"] = "Summarize the final results clearly. Format as plain text."
            if output.get("route") == "summarize" and "instruction_to_summarize" not in output:
                output["instruction_to_summarize"] = "Summarize the final results clearly. Format as plain text."
            conf = output.get("confidence", "0.0")
            if not isinstance(conf, str):
                conf = str(conf)
            output["confidence"] = conf
            if not isinstance(output.get("entities"), list):
                output["entities"] = []
            # Success block
            if session:
                session.add_perception_snapshot(
                    PerceptionSnapshot(
                        run_id=p_input["run_id"],
                        snapshot_type=p_input["snapshot_type"],
                        entities=output.get("entities", []),
                        result_requirement=str(output.get("result_requirement", "")),
                        original_goal_achieved=bool(output.get("original_goal_achieved", False)),
                        reasoning=str(output.get("reasoning", "")),
                        local_goal_achieved=bool(output.get("local_goal_achieved", False)),
                        local_reasoning=str(output.get("local_reasoning", "")),
                        last_tooluse_summary=str(output.get("last_tooluse_summary", "")),
                        solution_summary=str(output.get("solution_summary", "")),
                        confidence=conf,
                        route=str(output.get("route", "decision")),
                        timestamp=str(p_input.get("timestamp") or ""),
                        return_to=""
                    )
                )
            return output

        except Exception as e:
            log_error(f"🛑 EXCEPTION IN PERCEPTION: {e}")
            # Fallback output
            fallback_output = {
                "entities": [],
                "result_requirement": "N/A",
                "original_goal_achieved": False,
                "reasoning": "Perception failed to parse model output as JSON.",
                "local_goal_achieved": False,
                "local_reasoning": "Could not extract structured information.",
                "last_tooluse_summary": "None",
                "solution_summary": "Not ready yet",
                "confidence": "0.0",
                "route": "decision"
            }

            if session:
                try:
                    session.add_perception_snapshot(
                        PerceptionSnapshot(
                            run_id=p_input.get("run_id", str(uuid.uuid4())),
                            snapshot_type=p_input.get("snapshot_type", "unknown"),
                            entities=fallback_output["entities"],
                            result_requirement=fallback_output["result_requirement"],
                            original_goal_achieved=fallback_output["original_goal_achieved"],
                            reasoning=fallback_output["reasoning"],
                            local_goal_achieved=fallback_output["local_goal_achieved"],
                            local_reasoning=fallback_output["local_reasoning"],
                            last_tooluse_summary=fallback_output["last_tooluse_summary"],
                            solution_summary=fallback_output["solution_summary"],
                            confidence=str(fallback_output["confidence"]),
                            route=fallback_output["route"],
                            timestamp=str(p_input.get("timestamp") or ""),
                            return_to="",
                        )
                    )
                except Exception as snap_err:
                    log_error(f"🛑 Perception fallback snapshot skipped: {snap_err}")
            return fallback_output

def build_perception_input(query, memory, ctx, snapshot_type="user_query"):
    return {
        "current_time": datetime.utcnow().isoformat(),
        "run_id": f"{ctx.session_id}-P",
        "snapshot_type": snapshot_type,
        "original_query": query,
        "raw_input": query if snapshot_type == "user_query" else str(ctx.globals),
        "memory_excerpt": memory,
        "current_plan": getattr(ctx, "plan_graph", {}),
        "completed_steps": [ctx.graph.nodes[n]["data"].__dict__ for n in ctx.graph.nodes if ctx.graph.nodes[n]["data"].status == "completed"],
        "failed_steps": [ctx.graph.nodes[n]["data"].__dict__ for n in ctx.failed_nodes],
        "globals_schema": {
            k: (type(v).__name__, str(v)[:120]) for k, v in ctx.globals.items()
        },
        "timestamp": "...",
        "schema_version": 1
    }