from app.chat.provider import ReasoningFilter


def test_reasoning_filter_keeps_answer_and_handles_split_tags():
    reasoning_filter = ReasoningFilter()
    output = "".join(
        reasoning_filter.feed(fragment)
        for fragment in (
            "<thi",
            "nk>private analysis",
            " and hidden citation [S9]</think>",
            "Answer [S1]",
        )
    )
    output += reasoning_filter.finish()

    assert output == "Answer [S1]"


def test_reasoning_filter_preserves_regular_text_and_unclosed_reasoning_is_hidden():
    visible = ReasoningFilter()
    assert visible.feed("Normal answer") + visible.finish() == "Normal answer"

    hidden = ReasoningFilter()
    assert hidden.feed("<think>unfinished private reasoning") + hidden.finish() == ""
