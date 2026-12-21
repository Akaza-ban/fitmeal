"""ToolRegistry: đăng ký công cụ, sinh schema cho LLM, kiểm tra tham số và thực thi."""
from __future__ import annotations

from pydantic import ValidationError

from app.agent.tools import Tool, ToolContext, ToolResult


class ToolRegistry:
    def __init__(self, tools: list[Tool] | None = None):
        self.tools: dict[str, Tool] = {}
        for t in tools or []:
            self.register(t)

    def register(self, tool: Tool) -> None:
        self.tools[tool.name] = tool

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self.tools.values()]

    def execute(self, name: str, args: dict, ctx: ToolContext) -> ToolResult:
        tool = self.tools.get(name)
        if tool is None:
            return ToolResult(status="error", message=f"Công cụ “{name}” không tồn tại. Các công cụ có: "
                                                      f"{', '.join(self.tools)}.")
        if "_invalid" in args:
            return ToolResult(status="error", message=f"Tham số không phải JSON hợp lệ: {args['_invalid'][:200]}")
        try:
            parsed = tool.args_model.model_validate(args)
        except ValidationError as e:
            errs = "; ".join(f"{'.'.join(str(x) for x in er['loc'])}: {er['msg']}" for er in e.errors()[:5])
            return ToolResult(status="error", message=f"Tham số không hợp lệ cho {name}: {errs}. Hãy gọi lại với tham số đúng.")
        try:
            return tool.run(ctx, parsed)
        except Exception as e:  # không để lỗi công cụ làm sập cả lượt chat
            return ToolResult(status="error", message=f"Công cụ {name} lỗi: {type(e).__name__}: {e}"[:300])
