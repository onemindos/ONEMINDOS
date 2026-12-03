# SPDX-License-Identifier: Apache-2.0
"""LangGraph: `interrupt()` before a tool call becomes a OneMind query. pip install langgraph langchain."""

import os
import uuid

from _common import approve, list_directory, main, pieces


def build_graph(llm):
    from langchain_core.messages import ToolMessage
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, MessagesState, StateGraph
    from langgraph.types import interrupt

    bound = llm.bind_tools([list_directory])

    async def model(state: MessagesState):
        return {"messages": [await bound.ainvoke(state["messages"])]}

    def gate(state: MessagesState):  # pauses the graph; the caller resumes it with the owner's answer
        out = []
        for call in state["messages"][-1].tool_calls:
            allowed = interrupt({"tool": call["name"], "args": call["args"]})
            text = list_directory(**call["args"]) if allowed else "The owner did not approve this tool call."
            out.append(ToolMessage(text, tool_call_id=call["id"]))
        return {"messages": out}

    def route(state: MessagesState):
        return "gate" if getattr(state["messages"][-1], "tool_calls", None) else END

    graph = StateGraph(MessagesState)
    graph.add_node("model", model)
    graph.add_node("gate", gate)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route, ["gate", END])
    graph.add_edge("gate", "model")
    return graph.compile(checkpointer=InMemorySaver())


def make_handler(llm=None):
    from langgraph.types import Command

    if llm is None:
        from langchain.chat_models import init_chat_model

        llm = init_chat_model(os.environ.get("ONEMIND_MODEL", "openai:gpt-4.1"))
    graph = build_graph(llm)

    async def handler(text, ask):
        config = {"configurable": {"thread_id": uuid.uuid4().hex}}
        result = await graph.ainvoke({"messages": [("user", text)]}, config)
        while result.get("__interrupt__"):
            pending = result["__interrupt__"][0].value
            allowed = await approve(ask, pending["tool"], pending["args"])
            result = await graph.ainvoke(Command(resume=allowed), config)
        async for chunk in pieces(str(result["messages"][-1].content)):
            yield chunk

    return handler


if __name__ == "__main__":
    main(make_handler(), ["langgraph"])
