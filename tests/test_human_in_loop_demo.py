"""
Demo test for Human-in-the-Loop workflow

This test demonstrates the complete Agent-Initiated Retrieval process:
1. User asks a question requiring database access
2. Agent generates SQL command and suspends request
3. Human executes the query and returns results
4. Agent integrates results and generates final response
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from enterprise_support_agent.bot.agent import CustomerServiceAgent, ResponseMode
from enterprise_support_agent.config import Settings


@pytest.mark.asyncio
async def test_agent_initiated_retrieval_workflow():
    """
    Test the complete human-in-the-loop workflow
    
    Scenario: User asks "Can you check the status of order PO20240501?"
    Expected: Agent generates INTERNAL_COMMAND with SQL query
    """
    # Setup
    settings = Settings()
    agent = CustomerServiceAgent(settings)
    
    # Mock LLM to return INTERNAL_COMMAND response
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value="""
[INTERNAL_COMMAND]

1. Intent: Check order status
2. SQL: SELECT order_id, status, updated_at FROM orders WHERE order_id = 'PO20240501'
3. Backend Path: Order Management → Order Search
4. Response Strategy: Inform user based on order status
""")
    
    agent._llm_cache[agent.active_model] = mock_llm
    
    # Step 1: User asks question
    user_question = "Can you check the status of order PO20240501?"
    
    response = await agent.process_message(
        group_id=123456,
        user_id="user001",
        content=user_question,
    )
    
    # Verify: Agent should return INTERNAL_COMMAND mode
    assert response.mode == ResponseMode.INTERNAL_COMMAND
    assert "[INTERNAL_COMMAND]" in response.content
    assert "SELECT" in response.content
    assert "orders" in response.content
    assert "PO20240501" in response.content
    
    print("\n✅ Step 1: Agent generated INTERNAL_COMMAND")
    print(f"Mode: {response.mode}")
    print(f"SQL Query: {response.sql_query}")
    print(f"Content:\n{response.content}")
    
    # Step 2: Simulate human executing query and returning results
    # (In real scenario, human staff would execute this in backend system)
    mock_query_result = {
        "order_id": "PO20240501",
        "status": "Shipped",
        "updated_at": "2024-05-02 10:30:00"
    }
    
    print("\n✅ Step 2: Human executed query")
    print(f"Query Result: {mock_query_result}")
    
    # Step 3: Human returns results to Agent
    # Agent generates final response based on query results
    mock_llm.chat = AsyncMock(return_value=f"""
Your order PO20240501 is currently "Shipped".
Updated: 2024-05-02 10:30

The order has been dispatched and is on its way to you.
""")
    
    final_response = await agent.process_message(
        group_id=123456,
        user_id="user001",
        content=f"Query result: {mock_query_result}",
    )
    
    # Verify: Agent should return DIRECT_REPLY with integrated results
    assert final_response.mode == ResponseMode.DIRECT_REPLY
    assert "PO20240501" in final_response.content
    assert "Shipped" in final_response.content
    
    print("\n✅ Step 3: Agent generated final response")
    print(f"Mode: {final_response.mode}")
    print(f"Content:\n{final_response.content}")
    
    print("\n🎉 Complete Human-in-the-Loop workflow demonstrated!")


@pytest.mark.asyncio
async def test_direct_reply_mode():
    """
    Test direct reply mode for common questions
    
    Scenario: User asks "What does API error 401 mean?"
    Expected: Agent responds directly without human intervention
    """
    settings = Settings()
    agent = CustomerServiceAgent(settings)
    
    # Mock LLM to return direct answer
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value="""
Error 401 indicates authentication failure. Please check:
1. Is your API Key correct?
2. Has your API Key expired?
3. Does the request header include correct Authorization?
""")
    
    agent._llm_cache[agent.active_model] = mock_llm
    
    response = await agent.process_message(
        group_id=123456,
        user_id="user002",
        content="What does API error 401 mean?",
    )
    
    # Verify: Should be direct reply
    assert response.mode == ResponseMode.DIRECT_REPLY
    assert "401" in response.content
    assert "authentication" in response.content.lower()
    
    print("\n✅ Direct reply mode works correctly")
    print(f"Mode: {response.mode}")
    print(f"Content:\n{response.content}")


@pytest.mark.asyncio
async def test_boundary_mode():
    """
    Test boundary mode for out-of-scope questions
    
    Scenario: User asks about financial settlement
    Expected: Agent defines boundary and suggests proper channel
    """
    settings = Settings()
    agent = CustomerServiceAgent(settings)
    
    # Mock LLM to return boundary response
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value="""
This falls under financial settlement, which technical support cannot query.
Please contact the finance department or check official announcements.
""")
    
    agent._llm_cache[agent.active_model] = mock_llm
    
    response = await agent.process_message(
        group_id=123456,
        user_id="user003",
        content="When will I receive payment?",
    )
    
    # Verify: Should be boundary mode
    assert response.mode == ResponseMode.BOUNDARY
    assert "technical support cannot" in response.content
    
    print("\n✅ Boundary mode works correctly")
    print(f"Mode: {response.mode}")
    print(f"Content:\n{response.content}")


if __name__ == "__main__":
    """
    Run this test to see the complete Human-in-the-Loop workflow demonstration
    
    Usage:
        python -m pytest tests/test_human_in_loop_demo.py -v -s
    """
    import asyncio
    
    print("=" * 80)
    print("Human-in-the-Loop Workflow Demonstration")
    print("=" * 80)
    
    asyncio.run(test_agent_initiated_retrieval_workflow())
