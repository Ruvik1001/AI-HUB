from ai_hub_voice.intent import detect_voice_intent, should_reply_with_voice


def test_force_voice_strips_phrase():
    intent = detect_voice_intent("Ответь голосом, сколько будет 2+2?")
    assert intent.force_voice is True
    assert "голосом" not in intent.text.lower()
    assert "2+2" in intent.text


def test_force_text():
    intent = detect_voice_intent("ответь текстом кратко")
    assert intent.force_text is True
    assert should_reply_with_voice(
        mode="on", input_was_voice=True, force_voice=False, force_text=True
    ) is False


def test_mirror_mode():
    assert should_reply_with_voice(
        mode="mirror", input_was_voice=True, force_voice=False, force_text=False
    )
    assert not should_reply_with_voice(
        mode="mirror", input_was_voice=False, force_voice=False, force_text=False
    )
