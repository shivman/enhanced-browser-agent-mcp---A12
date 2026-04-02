import json
import uuid
from datetime import datetime

from perception.perception import Perception, build_perception_input
from decision.decision import Decision, build_decision_input
from summarization.summarizer import Summarizer
from browser.browser_agent import BrowserAgent, build_browser_input
from agent.contextManager import ContextManager
from agent.agentSession import AgentSession
from memory.memory_search import MemorySearch
from action.execute_step import execute_step_with_mode
from utils.utils import log_step, log_error, save_final_plan, log_json_block
import re

class Route:
    SUMMARIZE = "summarize"
    DECISION = "decision"
    BROWSER = "browser"

class StepType:
    ROOT = "ROOT"
    CODE = "CODE"


class AgentLoop:
    def __init__(self, perception_prompt, decision_prompt, summarizer_prompt, browser_prompt, multi_mcp, strategy="exploratory"):
        self.perception = Perception(perception_prompt)
        self.decision = Decision(decision_prompt, multi_mcp)
        self.summarizer = Summarizer(summarizer_prompt)
        self.browser = BrowserAgent(browser_prompt, multi_mcp=multi_mcp)
        self.multi_mcp = multi_mcp
        self.strategy = strategy
        
        # Initialize attributes
        self.final_output = None
        self.status = "pending"

    async def run(self, query: str):
        self._initialize_session(query)
        await self._run_initial_perception()

        if self._should_early_exit():
            if self.p_out.get("route") == Route.SUMMARIZE:
                return await self._summarize()
            elif self.p_out.get("route") == Route.BROWSER:
                return await self._browser()
            else:
                return await self._summarize()  # Default fallback

        # ✅ Missing early exit guard added
        if self.p_out.get("route") != Route.DECISION:
            log_error("🚩 Invalid perception route. Exiting.")
            return "Summary generation failed."

        await self._run_decision_loop()

        if self.status == "success":
            return self.final_output

        return await self._handle_failure()

    def _initialize_session(self, query):
        self.session_id = str(uuid.uuid4())
        self.ctx = ContextManager(self.session_id, query)
        self.session = AgentSession(self.session_id, query)
        self.query = query
        self.memory = MemorySearch().search_memory(query)
        q = (query or "").lower()
        is_live_form_task = (
            ("forms.gle" in q or "google form" in q or "form" in q)
            and any(k in q for k in ("fill", "submit", "enter", "complete", "visit"))
        )
        if is_live_form_task:
            # Prevent memory summaries from short-circuiting a live browser run.
            self.memory = []
        self.ctx.globals = {"memory": self.memory}

    async def _run_initial_perception(self):
        p_input = build_perception_input(self.query, self.memory, self.ctx)
        self.p_out = await self.perception.run(p_input, session=self.session)
        self._enforce_browser_for_form_tasks()

        self.ctx.add_step(step_id=StepType.ROOT, description="initial query", step_type=StepType.ROOT)
        self.ctx.mark_step_completed(StepType.ROOT)
        self.ctx.attach_perception(StepType.ROOT, self.p_out)

        log_json_block('📌 Perception output (ROOT)', self.p_out)
        self.ctx._print_graph(depth=2)


    def _enforce_browser_for_form_tasks(self):
        """Do not short-circuit from memory for explicit form-fill requests."""
        q = (self.query or '').lower()
        asks_form_fill = (
            ('forms.gle' in q or 'google form' in q or 'form' in q)
            and any(k in q for k in ('fill', 'submit', 'enter', 'complete'))
        )
        if not asks_form_fill:
            return

        # Force real browser execution for this run.
        self.p_out['original_goal_achieved'] = False
        self.p_out['local_goal_achieved'] = False
        self.p_out['route'] = Route.BROWSER
        instr = self.p_out.get('instruction_to_browser') or ''
        if not instr:
            url_match = re.search(r'https?://\S+', self.query or '')
            url = url_match.group(0) if url_match else 'https://forms.gle/6Nc6QaaJyDvePxLv7'
            self.p_out['instruction_to_browser'] = (
                f'Open {url}, fill all required fields with sensible test data, submit the form, and return a concise list of what was filled.'
            )

    def _should_early_exit(self) -> bool:
        return (
            self.p_out.get("original_goal_achieved") or
            self.p_out.get("route") == Route.SUMMARIZE or
            self.p_out.get("route") == Route.BROWSER
        )

    async def _summarize(self):
        return await self.summarizer.summarize(self.query, self.ctx, self.p_out, self.session)

    def _format_browser_agent_result(self, result) -> str:
        """Pretty-print dict results from BrowserAgent (e.g. known Google Form flow) for the user."""
        if not isinstance(result, dict):
            return f"Browser automation completed: {result}"
        lines: list[str] = []
        if result.get("success"):
            lines.append("Browser automation completed successfully.")
        else:
            err = result.get("error", "unknown error")
            lines.append(f"Browser automation finished with issues: {err}")
        filled = result.get("filled_fields")
        if filled:
            lines.append("")
            lines.append("Filled fields (canonical key → index & value):")
            lines.append(json.dumps(filled, indent=2, ensure_ascii=False))
        reported = result.get("reported_answers")
        if reported:
            lines.append("")
            lines.append("Report (question → answer):")
            lines.append(json.dumps(reported, indent=2, ensure_ascii=False))
        if not filled and not reported:
            lines.append("")
            lines.append(json.dumps(result, indent=2, ensure_ascii=False))
        return "\n".join(lines).strip()

    async def _browser(self):
        """Handle browser automation tasks"""
        instruction_to_browser = self.p_out.get("instruction_to_browser", "")
        
        log_step("🌐 [BROWSER AGENT] Starting browser automation task")
        try:
            # Call the BrowserAgent to handle the task
            result = await self.browser.run(instruction_to_browser, self.session)
            self.status = "success"
            self.final_output = self._format_browser_agent_result(result)
            return self.final_output
        except Exception as e:
            log_error(f"Browser automation failed: {e}")
            self.status = "failed"
            self.final_output = f"Browser automation failed: {str(e)}"
            return self.final_output

    async def _run_decision_loop(self):
        """Executes initial decision and begins step execution."""
        d_input = build_decision_input(self.ctx, self.query, self.p_out, self.strategy)
        d_out = await self.decision.run(d_input, session=self.session)

        log_json_block("📌 Decision Output", d_out)

        self.code_variants = d_out["code_variants"]
        self.next_step_id = d_out["next_step_id"]

        for node in d_out["plan_graph"]["nodes"]:
            self.ctx.add_step(
                step_id=node["id"],
                description=node["description"],
                step_type=StepType.CODE,
                from_node=StepType.ROOT
            )

        await self._execute_steps_loop()

    async def _execute_steps_loop(self):
        tracker = StepExecutionTracker(max_steps=12, max_retries=5)
        AUTO_EXECUTION_MODE = "fallback"
        previous_step_id = None

        while tracker.should_continue():
            tracker.increment()
            log_step(f"🔁 Loop {tracker.tries} — Executing step {self.next_step_id}")

            # Check for infinite loop
            if self.next_step_id == previous_step_id:
                log_error(f"🚨 Infinite loop detected: step {self.next_step_id} repeated")
                break

            if self.ctx.is_step_completed(self.next_step_id):
                log_step(f"✅ Step {self.next_step_id} already completed. Skipping.")
                previous_step_id = self.next_step_id
                self.next_step_id = self._pick_next_step(self.ctx)
                
                # If no more pending steps, we're done
                if self.next_step_id == StepType.ROOT and not self._has_pending_steps():
                    log_step("✅ All steps completed. Exiting execution loop.")
                    break
                continue

            retry_step_id = tracker.retry_step_id(self.next_step_id)
            success = await execute_step_with_mode(
                retry_step_id,
                self.code_variants,
                self.ctx,
                AUTO_EXECUTION_MODE,
                self.session,
                self.multi_mcp
            )

            if not success:
                self.ctx.mark_step_failed(self.next_step_id, "All fallback variants failed")
                tracker.record_failure(self.next_step_id)

                if tracker.has_exceeded_retries(self.next_step_id):
                    if self.next_step_id == StepType.ROOT:
                        if tracker.register_root_failure():
                            log_error("🚨 ROOT failed too many times. Halting execution.")
                            return
                    else:
                        log_error(f"⚠️ Step {self.next_step_id} failed too many times. Forcing replan.")
                        self.next_step_id = StepType.ROOT
                continue

            self.ctx.mark_step_completed(self.next_step_id)
            previous_step_id = self.next_step_id

            # 🔍 Perception after execution
            p_input = build_perception_input(self.query, self.memory, self.ctx, snapshot_type="step_result")
            self.p_out = await self.perception.run(p_input, session=self.session)

            self.ctx.attach_perception(self.next_step_id, self.p_out)
            log_json_block(f"📌 Perception output ({self.next_step_id})", self.p_out)
            self.ctx._print_graph(depth=3)

            if self.p_out.get("original_goal_achieved") or self.p_out.get("route") == Route.SUMMARIZE:
                self.status = "success"
                self.final_output = await self._summarize()
                return

            if self.p_out.get("route") == Route.BROWSER:
                log_step("🌐 [BROWSER AGENT] Starting browser automation task")
                try:
                    instruction_to_browser = self.p_out.get("instruction_to_browser", "")
                    result = await self.browser.run(instruction_to_browser, self.session)
                    self.status = "success"
                    self.final_output = f"Browser automation completed: {result}"
                    return
                except Exception as e:
                    log_error(f"Browser automation failed: {e}")
                    self.status = "failed"
                    self.final_output = f"Browser automation failed: {str(e)}"
                    return

            if self.p_out.get("route") != Route.DECISION:
                log_error("🚩 Invalid route from perception. Exiting.")
                return

            # 🔁 Decision again
            d_input = build_decision_input(self.ctx, self.query, self.p_out, self.strategy)
            d_out = await self.decision.run(d_input, session=self.session)

            log_json_block(f"📌 Decision Output ({tracker.tries})", d_out)

            self.next_step_id = d_out["next_step_id"]
            self.code_variants = d_out["code_variants"]
            plan_graph = d_out["plan_graph"]
            self.update_plan_graph(self.ctx, plan_graph, self.next_step_id)

    async def _handle_failure(self):
        log_error(f"❌ Max steps reached. Halting at {self.next_step_id}")
        self.ctx._print_graph(depth=3)

        self.session.status = "failed"
        self.session.completed_at = datetime.utcnow().isoformat()

        save_final_plan(self.session_id, {
            "context": self.ctx.get_context_snapshot(),
            "session": self.session.to_json(),
            "status": "failed",
            "final_step_id": self.ctx.get_latest_node(),
            "reason": "Agent halted after max iterations or step failures.",
            "timestamp": datetime.utcnow().isoformat(),
            "original_query": self.ctx.original_query
        })

        return "⚠️ Agent halted after max iterations."

    def update_plan_graph(self, ctx, plan_graph, from_step_id):
        for node in plan_graph["nodes"]:
            step_id = node["id"]
            if step_id in ctx.graph.nodes:
                existing = ctx.graph.nodes[step_id]["data"]
                if existing.status != "pending":
                    continue
            ctx.add_step(step_id, description=node["description"], step_type=StepType.CODE, from_node=from_step_id)

    def _pick_next_step(self, ctx) -> str:
        for node_id in ctx.graph.nodes:
            node = ctx.graph.nodes[node_id]["data"]
            if node.status == "pending":
                return node.index
        return StepType.ROOT

    def _get_retry_step_id(self, step_id, failed_step_attempts):
        attempts = failed_step_attempts.get(step_id, 0)
        return f"{step_id}F{attempts}" if attempts > 0 else step_id

    def _has_pending_steps(self) -> bool:
        """Check if there are any pending steps in the context"""
        for node_id in self.ctx.graph.nodes:
            node = self.ctx.graph.nodes[node_id]["data"]
            if node.status == "pending":
                return True
        return False


class StepExecutionTracker:
    def __init__(self, max_steps=12, max_retries=3):
        self.max_steps = max_steps
        self.max_retries = max_retries
        self.attempts = {}
        self.tries = 0
        self.root_failures = 0

    def increment(self):
        self.tries += 1

    def record_failure(self, step_id):
        self.attempts[step_id] = self.attempts.get(step_id, 0) + 1

    def retry_step_id(self, step_id):
        attempts = self.attempts.get(step_id, 0)
        return f"{step_id}F{attempts}" if attempts > 0 else step_id

    def should_continue(self):
        return self.tries < self.max_steps

    def has_exceeded_retries(self, step_id):
        return self.attempts.get(step_id, 0) >= self.max_retries

    def register_root_failure(self):
        self.root_failures += 1
        return self.root_failures >= 2
