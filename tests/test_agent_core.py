"""Tests for agent/core.py — provider selection, model defaults, message helpers."""

import pytest
from unittest.mock import patch, MagicMock

from agent.core import (
    _default_model,
    _user_msg,
    _assistant_msg,
    _auto_detect_provider,
    get_provider,
    PROVIDER_OPENAI,
    PROVIDER_GEMINI,
    PROVIDER_ANTHROPIC,
    PROVIDER_CLAUDE_CLI,
    PROVIDER_OLLAMA,
    PROVIDER_GEMINI_SUB,
    OPENAI_DEFAULT_MODEL,
    GEMINI_DEFAULT_MODEL,
    ANTHROPIC_DEFAULT_MODEL,
    OLLAMA_DEFAULT_MODEL,
    ClaudeCLIProvider,
    OpenAIProvider,
    MAX_TOOL_ROUNDS,
    ALL_PROVIDERS,
    _print_tool_call,
)


# ── Default model selection ──────────────────────────────────


class TestDefaultModel:
    def test_openai(self):
        assert _default_model(PROVIDER_OPENAI) == OPENAI_DEFAULT_MODEL

    def test_gemini(self):
        assert _default_model(PROVIDER_GEMINI) == GEMINI_DEFAULT_MODEL

    def test_anthropic(self):
        assert _default_model(PROVIDER_ANTHROPIC) == ANTHROPIC_DEFAULT_MODEL

    def test_ollama(self):
        assert _default_model(PROVIDER_OLLAMA) == OLLAMA_DEFAULT_MODEL

    def test_unknown_falls_back_to_anthropic(self):
        assert _default_model("unknown") == ANTHROPIC_DEFAULT_MODEL

    def test_claude_cli_gets_anthropic_model(self):
        assert _default_model(PROVIDER_CLAUDE_CLI) == ANTHROPIC_DEFAULT_MODEL

    def test_gemini_sub(self):
        assert _default_model(PROVIDER_GEMINI_SUB) == GEMINI_DEFAULT_MODEL


# ── Auto-detect provider ────────────────────────────────────


class TestAutoDetectProvider:
    def test_openai_key_detected(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        assert _auto_detect_provider() == PROVIDER_OPENAI

    def test_anthropic_key_detected(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
        assert _auto_detect_provider() == PROVIDER_ANTHROPIC

    def test_gemini_key_detected(self, monkeypatch):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
        assert _auto_detect_provider() == PROVIDER_GEMINI


# ── Message helpers ──────────────────────────────────────────


class TestMessageHelpers:
    def test_user_msg(self):
        msg = _user_msg("hello")
        assert msg["role"] == "user"
        assert msg["content"] == "hello"

    def test_assistant_msg(self):
        msg = _assistant_msg("response")
        assert msg["role"] == "assistant"
        assert msg["content"] == "response"

    def test_user_msg_empty(self):
        msg = _user_msg("")
        assert msg["content"] == ""

    def test_assistant_msg_multiline(self):
        msg = _assistant_msg("line1\nline2")
        assert "\n" in msg["content"]


# ── Provider constants ───────────────────────────────────────


class TestProviderConstants:
    def test_all_providers_list(self):
        assert PROVIDER_ANTHROPIC in ALL_PROVIDERS
        assert PROVIDER_OPENAI in ALL_PROVIDERS
        assert PROVIDER_GEMINI in ALL_PROVIDERS
        assert PROVIDER_CLAUDE_CLI in ALL_PROVIDERS
        assert PROVIDER_OLLAMA in ALL_PROVIDERS

    def test_max_tool_rounds(self):
        assert MAX_TOOL_ROUNDS > 0
        assert isinstance(MAX_TOOL_ROUNDS, int)


# ── OpenAI provider (mocked) ────────────────────────────────


class TestOpenAIProvider:
    def test_construction_with_env_key(self, monkeypatch):
        """OpenAIProvider should construct when OPENAI_API_KEY is set."""
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")

        # Mock the openai import
        mock_sdk = MagicMock()
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.core import OpenAIProvider
            from agent.tools import build_registry

            reg = build_registry()
            p = OpenAIProvider(
                model="gpt-4o",
                registry=reg,
                system_prompt="test",
            )
            assert "OpenAI" in p.provider_name

    def test_custom_base_url_in_provider_name(self, monkeypatch):
        """Custom base URL should show in provider_name."""
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        mock_sdk = MagicMock()
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.core import OpenAIProvider
            from agent.tools import build_registry

            reg = build_registry()
            p = OpenAIProvider(
                model="llama3",
                registry=reg,
                system_prompt="test",
                base_url="http://localhost:11434/v1",
            )
            assert "localhost" in p.provider_name


# ── Anthropic provider (mocked) ──────────────────────────────


class TestAnthropicProvider:
    def test_missing_key_raises(self, monkeypatch):
        """AnthropicProvider should raise when no API key available."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.setenv("_CLI_BATCH_MODE", "1")  # prevent interactive prompt
        mock_sdk = MagicMock()
        with (
            patch.dict("sys.modules", {"anthropic": mock_sdk}),
            patch("config.credentials._kr_get", return_value=None),
        ):
            from agent.core import AnthropicProvider
            from agent.tools import build_registry

            reg = build_registry()
            with pytest.raises(RuntimeError):
                AnthropicProvider(
                    model="claude-opus-4-5",
                    registry=reg,
                    system_prompt="test",
                )


# ── Claude CLI provider ─────────────────────────────────────


class TestClaudeCLIProvider:
    def test_missing_cli_raises(self, monkeypatch):
        """ClaudeCLIProvider should raise if claude CLI is not found."""
        import shutil

        with patch.object(shutil, "which", return_value=None):
            from agent.tools import build_registry

            reg = build_registry()
            with pytest.raises(RuntimeError, match="Claude CLI not found"):
                ClaudeCLIProvider(
                    model="claude-opus-4-5",
                    registry=reg,
                    system_prompt="test",
                )

    def test_provider_name(self, monkeypatch):
        """Provider name should mention subscription."""
        with patch("shutil.which", return_value="/usr/bin/claude"):
            from agent.tools import build_registry

            reg = build_registry()
            p = ClaudeCLIProvider(
                model="claude-opus-4-5",
                registry=reg,
                system_prompt="test",
            )
            assert "Subscription" in p.provider_name or "CLI" in p.provider_name


# ── Symbol extraction ───────────────────────────────────────


class TestExtractSymbol:
    """_extract_symbol: natural-language names vs explicit tickers."""

    @pytest.fixture
    def provider(self):
        # _extract_symbol reads only class-level state.
        return ClaudeCLIProvider.__new__(ClaudeCLIProvider)

    # ── Reported false positives (#221) ──────────────────────

    def test_results_does_not_select_lt(self, provider):
        # #221 owns symbol extraction; SME data/paper-trading stays in #222.
        text = "Analyse TECHD-SM. Consider the results, collections and the order book"
        assert provider._extract_symbol(text) == "TECHD-SM"

    def test_results_alone_does_not_select_lt(self, provider):
        assert provider._extract_symbol("the results were in line with estimates") == ""

    def test_switch_and_pitch_do_not_select_itc(self, provider):
        assert provider._extract_symbol("check the switch and pitch") == ""

    def test_short_alias_inside_word_is_not_a_match(self, provider):
        assert provider._extract_symbol("the halts were temporary") == ""

    def test_ampersand_alias_inside_plural_is_not_a_match(self, provider):
        assert provider._extract_symbol("m&ms") == ""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("a multibagger stock", ""),
            ("the collections were delayed", ""),
            ("the order book was thin", ""),
            ("results_lt", ""),
            ("results-lt", ""),
            ("hdfc_bank", ""),
            ("tata_motors", ""),
            ("m&m_extra", ""),
            ("m&m-extra", ""),
            ("COVID-19", ""),
            ("(reliance)", "RELIANCE"),
            ('"reliance"', "RELIANCE"),
            ("reliance?", "RELIANCE"),
            ("HDFC Bank.", "HDFCBANK"),
            ("Tata Motors", "TATAMOTORS"),
            ("M&M’s results", "M&M"),
            ("hdfc-bank", "HDFCBANK"),
            ("tata-motors", "TATAMOTORS"),
            ("bajaj-auto", "BAJAJ-AUTO"),
            ("bajaj-auto-extra", ""),
            ("bajaj-auto_extra", ""),
            ("prefix_bajaj-auto", ""),
            ("bajaj-auto_2", ""),
            ("hdfc-bank_extra", ""),
            ("BAJAJ-AUTO_EXTRA", ""),
        ],
    )
    def test_word_boundaries_and_alias_punctuation(self, provider, text, expected):
        assert provider._extract_symbol(text) == expected

    # ── Natural-language names and dictionary aliases ────────

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("reliance", "RELIANCE"),
            ("How is Reliance doing?", "RELIANCE"),
            ("analyse larsen", "LT"),
            ("What is the lt quote?", "LT"),
            ("hdfc bank", "HDFCBANK"),
            ("compare hdfc bank and hdfc", "HDFCBANK"),
            ("HDFC Bank", "HDFCBANK"),
            ("HDFC BANK and reliance", "HDFCBANK"),
            ("INFOSYS", "INFY"),
            ("TATA MOTORS", "TATAMOTORS"),
            ("Analyse Bajaj-Auto", "BAJAJ-AUTO"),
            ("Analyse TECHD. Consider the results", "TECHD"),
            ("m&m", "M&M"),
            ("M&M's results", "M&M"),
        ],
    )
    def test_company_names_and_tickers(self, provider, text, expected):
        assert provider._extract_symbol(text) == expected

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("TECHD-SM", "TECHD-SM"),
            ("NSE:TECHD-SM", "TECHD-SM"),
            ("TECHD-SM and reliance", "TECHD-SM"),
            ("NSE:TECHD-SM and reliance", "TECHD-SM"),
            ("TECHD-SM's results", "TECHD-SM"),
            ("TECHD-SM’s results", "TECHD-SM"),
            ("TECHD-SM.NS", "TECHD-SM"),
            ("TECHD-SM.NS and reliance", "TECHD-SM"),
            ("BAJAJ-AUTO", "BAJAJ-AUTO"),
            ("BAJAJ-AUTO and TECHD-SM", "BAJAJ-AUTO"),
            (
                "Analyse TECHD-SM. Consider the results, collections and the "
                "order book. What about BAJAJ-AUTO?",
                "BAJAJ-AUTO",
            ),
            ("NSE:BAJAJ-AUTO looks strong", "BAJAJ-AUTO"),
            ("NSE:TECHD-SM.NS", "TECHD-SM"),
            ("TATA-MOTORS", "TATAMOTORS"),
            ("HDFC-BANK", "HDFCBANK"),
            ("ICICI-BANK", "ICICIBANK"),
            ("TATA-STEEL", "TATASTEEL"),
            ("BAJAJ-FINANCE", "BAJFINANCE"),
            ("ADANI-PORTS", "ADANIPORTS"),
            ("TECHD_SM", ""),
            ("TECHD-SM_extra", ""),
        ],
    )
    def test_hyphenated_explicit_tickers(self, provider, text, expected):
        assert provider._extract_symbol(text) == expected

    # ── Explicit tickers and noise words ─────────────────────

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("RELIANCE", "RELIANCE"),
            ("BUY RELIANCE", "RELIANCE"),
            ("I am BUYING RELIANCE", "RELIANCE"),
            ("NSE:RELIANCE", "RELIANCE"),
            ("BSE:TCS looks strong", "TCS"),
            ("NSE:HDFC BANK", "HDFCBANK"),
            ("NSE:TATA MOTORS", "TATAMOTORS"),
            ("NSE:ICICI BANK", "ICICIBANK"),
            ("NSE:STATE BANK", "SBIN"),
            ("NSE:TATA MOTORS_extra", ""),
            ("NSE:STATE BANK_extra", ""),
            ("NSE:BAJAJ AUTO_extra", ""),
            ("NSE:TATA MOTORSX", ""),
            ("NSE:INFOSYS", "INFY"),
            ("NSE:HDFC-BANK", "HDFCBANK"),
            ("NSE:TCS/NS", "TCS"),
            ("Compare TCS with reliance", "TCS"),
            ("HAL and reliance", "HAL"),
            ("NSE:HAL and reliance", "HAL"),
            ("NSE:HAL’s", "HAL"),
            ("NSE:HAL}", "HAL"),
            ("NSE:HAL–", "HAL"),
            ("TECHD and reliance", "TECHD"),
            ("BUY TECHD", "TECHD"),
            ("NSE:NIFTY and NSE:HAL", "HAL"),
            ("NSE:NIFTY and NSE:TECHD-SM", "TECHD-SM"),
            ("NSE:VIX and BSE:TCS looks strong", "TCS"),
            ("(NSE:HAL)", "HAL"),
            ("NSE:HAL, reliance", "HAL"),
            ("NSE:HAL_", ""),
            ("BUY", ""),
            ("NSE:NIFTY", ""),
        ],
    )
    def test_explicit_symbols_and_noise_words(self, provider, text, expected):
        assert provider._extract_symbol(text) == expected

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("I am BUYING reliance", "RELIANCE"),
            ("COMPARE reliance with HAL", "HAL"),
            ("WHAT about reliance", "RELIANCE"),
            ("SHOW TECHD", "TECHD"),
            ("ORDER reliance", "RELIANCE"),
            ("STOCK HAL", "HAL"),
            ("HELLO INFOSYS", "INFY"),
            ("HELLO HDFC BANK", "HDFCBANK"),
            ("HELLO TATA MOTORS", "TATAMOTORS"),
            ("LARSEN & TOUBRO", "LT"),
            ("P&L of reliance", "RELIANCE"),
            ("R&D spending of reliance", "RELIANCE"),
            ("M&A activity in reliance", "RELIANCE"),
            ("HELLO reliance", "RELIANCE"),
            ("HAL.NS", "HAL"),
            ("HAL’s results", "HAL"),
        ],
    )
    def test_ordinary_uppercase_words_do_not_hijack(self, provider, text, expected):
        assert provider._extract_symbol(text) == expected

    @pytest.mark.parametrize("keyword", list(ClaudeCLIProvider._KEYWORD_TOOL_MAP))
    def test_uppercase_keyword_words_do_not_hijack_alias(self, provider, keyword):
        assert provider._extract_symbol(f"{keyword.upper()} reliance") == "RELIANCE"

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("HELLO HAL", "HAL"),
            ("HELLO TECHD", "TECHD"),
            ("HAL TECHD", ""),
            ("FOO BAR", ""),
            ("HELLO HAL and reliance", "HAL"),
            ("HAL HAL", "HAL"),
            ("HELLO TCS", "TCS"),
            ("HELLO RELIANCE", "RELIANCE"),
        ],
    )
    def test_ambiguous_uppercase_fallback_does_not_guess(self, provider, text, expected):
        assert provider._extract_symbol(text) == expected


# ── Print tool call ──────────────────────────────────────────


class TestPrintToolCall:
    def test_does_not_raise(self):
        """_print_tool_call should not raise on any input."""
        _print_tool_call("get_quote", {"symbol": "RELIANCE"})
        _print_tool_call("unknown_tool", {})
        _print_tool_call("tool", {"a": 1, "b": [1, 2, 3]})


# ── Ollama provider ──────────────────────────────────────────


class TestOllamaProvider:
    """Ollama routes through OpenAIProvider with a local base_url. No API key needed."""

    def _mock_sdk(self):
        return MagicMock()

    def test_get_provider_ollama_returns_openai_provider(self, monkeypatch):
        """get_provider('ollama') should return an OpenAIProvider instance."""
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        mock_sdk = self._mock_sdk()
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.tools import build_registry

            p = get_provider(provider="ollama", registry=build_registry())
        assert isinstance(p, OpenAIProvider)

    def test_default_model_is_llama31(self):
        """Default Ollama model should be llama3.1."""
        assert _default_model(PROVIDER_OLLAMA) == OLLAMA_DEFAULT_MODEL
        assert OLLAMA_DEFAULT_MODEL == "llama3.1"

    def test_default_base_url_is_localhost(self, monkeypatch):
        """Without OLLAMA_BASE_URL set, should use localhost:11434."""
        monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        mock_sdk = self._mock_sdk()
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.tools import build_registry

            p = get_provider(provider="ollama", registry=build_registry())
        assert "localhost" in p.provider_name
        assert "11434" in p.provider_name

    def test_custom_base_url_via_env(self, monkeypatch):
        """OLLAMA_BASE_URL env var should override the default endpoint."""
        monkeypatch.setenv("OLLAMA_BASE_URL", "http://192.168.1.10:11434/v1")
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        mock_sdk = self._mock_sdk()
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.tools import build_registry

            p = get_provider(provider="ollama", registry=build_registry())
        assert "192.168.1.10" in p.provider_name

    def test_custom_model_via_env(self, monkeypatch):
        """OLLAMA_MODEL env var should override the default model."""
        monkeypatch.setenv("OLLAMA_MODEL", "mistral-nemo")
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        mock_sdk = self._mock_sdk()
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.tools import build_registry

            p = get_provider(provider="ollama", registry=build_registry())
        assert p.model == "mistral-nemo"

    def test_auto_detect_from_ollama_base_url(self, monkeypatch):
        """Setting OLLAMA_BASE_URL should auto-detect Ollama as the provider."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
        assert _auto_detect_provider() == PROVIDER_OLLAMA

    def test_auto_detect_from_ollama_model_env(self, monkeypatch):
        """Setting OLLAMA_MODEL should auto-detect Ollama as the provider."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5-coder")
        assert _auto_detect_provider() == PROVIDER_OLLAMA

    def test_provider_name_includes_model(self, monkeypatch):
        """provider_name should show host and model for Ollama."""
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
        mock_sdk = self._mock_sdk()
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.tools import build_registry

            p = get_provider(provider="ollama", registry=build_registry())
        # Should look like "localhost:11434 / llama3.1"
        assert OLLAMA_DEFAULT_MODEL in p.provider_name

    def test_no_api_key_required(self, monkeypatch):
        """Ollama should construct without any API key in the environment."""
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
        mock_sdk = self._mock_sdk()
        # Should not raise even with no keys set
        with patch.dict("sys.modules", {"openai": mock_sdk}):
            from agent.tools import build_registry

            p = get_provider(provider="ollama", registry=build_registry())
        assert p is not None
