import os, pytest
@pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY")
@pytest.mark.asyncio
async def test_openai_live():
    from app.services.ai.analysis import analyze_transcript
    r = await analyze_transcript(os.environ["OPENAI_API_KEY"], "gpt-4o-mini", "[00:01] A: We decided Friday.", "en")
    assert r["summary"]
@pytest.mark.skipif(not os.environ.get("RECALL_API_KEY"), reason="needs RECALL_API_KEY + real meeting")
@pytest.mark.asyncio
async def test_recall_live():
    pytest.skip("Manual: create a test Zoom/Meet/Teams meeting, admit the bot, verify transcript webhook.")
