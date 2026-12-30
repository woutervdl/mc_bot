from metac.run_summary import summarize


def test_summary_counts_tools_and_masks_secrets():
    msgs = [
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "metac open"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "x"}},
        ]}},
        {"type": "result", "num_turns": 3, "duration_ms": 4000, "total_cost_usd": 0.5,
         "permission_denials_count": 1,
         "usage": {"input_tokens": 10, "output_tokens": 20},
         "result": "Done. token 0123456789abcdef0123456789abcdef01234567"},
    ]
    out = summarize(msgs)
    assert "Beurten: 3" in out and "`metac open`" in out and "Bash 1x" in out
    assert "invoer 10, uitvoer 20" in out and "Geweigerde tools: 1" in out
    assert "0123456789abcdef" not in out and "***" in out


def test_summary_without_result():
    assert "Beurten: ?" in summarize([])


def test_summary_reads_the_list_of_denied_tools():
    out = summarize([{"type": "result", "permission_denials": [{"tool_name": "WebFetch"}, {"tool_name": "WebFetch"}]}])
    assert "Geweigerde tools: 2 (WebFetch)" in out
    assert "Geweigerde tools: 0" in summarize([{"type": "result", "permission_denials": []}])
