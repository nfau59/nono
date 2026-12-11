import time
import unittest

from helpers import FakeModelServer, TempHome

from nono.models import Provider


def openai_text(*parts, usage=(10, 5)):
    out = [{"choices": [{"delta": {"content": p}}]} for p in parts]
    out.append({"choices": [], "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]}})
    out.append("[DONE]")
    return out


def openai_tool(name, args_json, call_id="call_1"):
    half = len(args_json) // 2
    return [
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": call_id, "function": {"name": name, "arguments": ""}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": args_json[:half]}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": args_json[half:]}}]}}]},
        {"choices": [], "usage": {"prompt_tokens": 20, "completion_tokens": 8}},
        "[DONE]",
    ]


def anthropic_stream(blocks, usage=(12, 6)):
    ev = [("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": usage[0]}}})]
    for i, b in enumerate(blocks):
        if b[0] == "text":
            ev.append(("content_block_start", {"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}}))
            ev.append(("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": b[1]}}))
        else:
            ev.append(("content_block_start", {"type": "content_block_start", "index": i,
                                               "content_block": {"type": "tool_use", "id": b[1], "name": b[2], "input": {}}}))
            ev.append(("content_block_delta", {"type": "content_block_delta", "index": i,
                                               "delta": {"type": "input_json_delta", "partial_json": b[3]}}))
        ev.append(("content_block_stop", {"type": "content_block_stop", "index": i}))
    ev.append(("message_delta", {"type": "message_delta", "usage": {"output_tokens": usage[1]}}))
    ev.append(("message_stop", {"type": "message_stop"}))
    return ev


class ProviderTest(unittest.TestCase):
    def test_openai_stream_text_tools_usage(self):
        srv = FakeModelServer([openai_text("Hel", "lo"), openai_tool("remember", '{"fact": "likes tea"}')])
        try:
            p = Provider({"model": {"provider": "custom", "base_url": srv.url, "model": "m", "api_key": "k"}})
            evs = list(p.stream("sys", [{"role": "user", "content": "hi"}]))
            self.assertEqual("".join(e["text"] for e in evs if e["type"] == "text"), "Hello")
            self.assertEqual([e for e in evs if e["type"] == "usage"], [{"type": "usage", "in": 10, "out": 5}])
            evs = list(p.stream("sys", [{"role": "user", "content": "x"}], [{"name": "remember", "description": "d", "parameters": {}}]))
            call = next(e for e in evs if e["type"] == "tool_call")
            self.assertEqual((call["name"], call["args"]), ("remember", {"fact": "likes tea"}))
            req = srv.requests[0]
            self.assertEqual(req["path"], "/chat/completions")
            self.assertEqual(req["headers"]["authorization"], "Bearer k")
            self.assertEqual(req["body"]["messages"][0], {"role": "system", "content": "sys"})
            self.assertEqual(srv.requests[1]["body"]["tools"][0]["type"], "function")
            self.assertEqual(p.list_models(), ["fake-large", "fake-small"])
        finally:
            srv.close()

    def test_anthropic_stream_and_message_shape(self):
        srv = FakeModelServer([anthropic_stream([("text", "Sure. "), ("tool", "tu_1", "search_knowledge", '{"query": "q"}')])])
        try:
            p = Provider({"model": {"provider": "anthropic", "base_url": srv.url, "model": "claude-x", "api_key": "k"}})
            history = [{"role": "assistant", "content": "earlier"},
                       {"role": "user", "content": "hi"},
                       {"role": "assistant", "content": "", "tool_calls": [{"id": "a", "name": "remember", "args": {"fact": "f"}}]},
                       {"role": "tool", "tool_call_id": "a", "name": "remember", "content": "saved"}]
            evs = list(p.stream("sys", history, [{"name": "search_knowledge", "description": "d", "parameters": {"type": "object"}}]))
            self.assertEqual("".join(e["text"] for e in evs if e["type"] == "text"), "Sure. ")
            call = next(e for e in evs if e["type"] == "tool_call")
            self.assertEqual((call["id"], call["args"]), ("tu_1", {"query": "q"}))
            self.assertEqual(sum(e["in"] for e in evs if e["type"] == "usage"), 12)
            self.assertEqual(sum(e["out"] for e in evs if e["type"] == "usage"), 6)
            req = srv.requests[0]
            self.assertEqual(req["path"], "/v1/messages")
            self.assertEqual(req["headers"]["x-api-key"], "k")
            msgs = req["body"]["messages"]
            self.assertEqual(msgs[0]["role"], "user")  # must start with a user turn
            self.assertEqual(msgs[-1]["content"][0]["type"], "tool_result")
            self.assertEqual(req["body"]["tools"][0]["input_schema"], {"type": "object"})
        finally:
            srv.close()


class AssistantLoopTest(TempHome):
    def test_tool_round_trip_through_a_real_http_model(self):
        from nono.server import App
        srv = FakeModelServer([openai_tool("remember", '{"fact": "prefers short answers"}'), openai_text("Noted.")])
        try:
            app = App()
            app.config.update({"model": {"provider": "custom", "base_url": srv.url, "model": "m"}})
            events = list(app.assistant.chat("remember I like short answers"))
            kinds = [e["type"] for e in events]
            self.assertEqual(kinds[0], "start")
            self.assertIn("tool", kinds)
            self.assertEqual(kinds[-1], "done")
            self.assertEqual(app.memory.list()[0]["text"], "prefers short answers")
            second = srv.requests[1]["body"]["messages"]
            self.assertEqual(second[-1]["role"], "tool")
            self.assertEqual(second[-2]["tool_calls"][0]["function"]["name"], "remember")
            # the saved memory reaches the next system prompt
            system, _ = app.assistant.system_prompt("hello")
            self.assertIn("prefers short answers", system)
            self.assertGreater(app.db.one("SELECT SUM(tokens_in) n FROM usage")["n"], 0)
        finally:
            srv.close()

    def test_model_error_is_reported_not_raised(self):
        from nono.server import App
        app = App()
        app.config.update({"model": {"provider": "custom", "base_url": "http://127.0.0.1:9", "model": "m"}})
        events = list(app.assistant.chat("hi"))
        self.assertEqual(events[-1]["type"], "error")

    def test_demo_delegation_runs_a_task_and_reports_back(self):
        from nono.server import App
        app = App()
        app.config.update({"agents": {"default": "model"}})
        events = list(app.assistant.chat("帮我整理一份周报模板"))
        tool = next(e for e in events if e["type"] == "tool")
        tid = tool["info"]["task_id"]
        for _ in range(50):
            if app.runner.get(tid)["status"] == "done":
                break
            time.sleep(0.1)
        self.assertEqual(app.runner.get(tid)["status"], "done")
        time.sleep(0.1)
        msgs = app.db.q("SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (events[0]["conversation_id"],))
        self.assertIn('"task"', msgs[-1]["meta"])


if __name__ == "__main__":
    unittest.main()
