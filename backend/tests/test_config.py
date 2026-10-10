"""``config``'s number parsers (B1c REVISION 3 / 5(c)): a value from the environment is a finite number or the
default. ``nan`` and ``inf`` parse as floats and then quietly disable what they were meant to bound —
``min(nan, 25)`` is ``nan``, so a ``nan`` budget passes every ceiling — and ``int(float("nan"))`` raised at boot."""

from __future__ import annotations

import pytest

import phiuto.config as config


@pytest.mark.parametrize("raw", ["nan", "NaN", "-nan", "inf", "-inf", "Infinity", "1e999", "-1e999", "lots", ""])
def test_a_number_from_the_environment_is_finite_or_the_default(raw):
    assert config.env_float({"PHIUTO_BUDGET_EUR": raw}, "PHIUTO_BUDGET_EUR", 4.0) == 4.0
    assert config.env_int({"PHIUTO_PORT": raw}, "PHIUTO_PORT", 8000) == 8000


def test_a_finite_number_is_read_as_it_is_written():
    assert config.env_float({"PHIUTO_BUDGET_EUR": " 2.5 "}, "PHIUTO_BUDGET_EUR", 4.0) == 2.5
    assert config.env_float({"PHIUTO_BUDGET_EUR": "-1"}, "PHIUTO_BUDGET_EUR", 4.0) == -1.0, "bounds are the caller's"
    assert config.env_int({"PHIUTO_PORT": "9001"}, "PHIUTO_PORT", 8000) == 9001
    assert config.env_int({"PHIUTO_PORT": "9001.9"}, "PHIUTO_PORT", 8000) == 9001


def test_settings_boot_on_nonsense_numbers_with_their_defaults(monkeypatch, tmp_path):
    env = {"PHIUTO_PORT": "nan", "PHIUTO_BUDGET_EUR": "nan", "PHIUTO_MAX_MINUTES": "inf", "PHIUTO_N_LEADS": "-inf",
           "PHIUTO_RENDER_CAP": "1e999", "PHIUTO_SEARCH_QUERY_CAP": "nan", "PHIUTO_DATA_DIR": str(tmp_path)}
    monkeypatch.setattr(config, "load_env", lambda: dict(env))
    settings = config.get_settings()
    assert (settings.port, settings.budget_eur, settings.max_minutes, settings.default_n_leads) == (8000, 4.0, 20.0, 10)
    assert (settings.render_cap, settings.search_query_cap) == (25, 60)


# ── WP11: the one set of environment parsers ─────────────────────────────────


def test_a_bound_clamps_a_number_and_a_non_finite_one_is_still_the_default_not_the_bound():
    env = {"A": "500", "B": "-5", "C": "nan", "D": "inf", "E": ""}
    assert config.env_float(env, "A", 4.0, low=0.0, high=100.0) == 100.0
    assert config.env_float(env, "B", 4.0, low=0.0) == 0.0
    assert config.env_float(env, "C", 4.0, low=0.0, high=100.0) == 4.0           # not 100: nan is nonsense, not "large"
    assert config.env_float(env, "D", 4.0, low=0.0, high=100.0) == 4.0
    assert config.env_float(env, "E", 4.0, low=0.0, high=100.0) == 4.0
    assert config.env_int(env, "A", 1, low=1, high=50) == 50 and config.env_int({"P": "9001.9"}, "P", 1) == 9001


@pytest.mark.parametrize("raw, expected", [("1", True), ("true", True), ("YES", True), (" On ", True), ("0", False), ("no", False),
                                           ("off", False), ("", False), ("enabled", False), ("2", False)])
def test_a_flag_says_yes_only_in_the_words_documented_and_an_empty_value_is_no(raw, expected):
    assert config.env_flag({"K": raw}, "K") is expected
    assert config.env_flag({"K": raw}, "K", True) is expected, "set to something (even nothing) is an answer: no default"


def test_an_unset_flag_is_its_default():
    assert config.env_flag({}, "K") is False and config.env_flag({}, "K", True) is True


def test_offline_keeps_the_narrower_set_and_on_does_not_switch_it_on():
    assert config.OFFLINE_YES < config.FLAG_YES and config.FLAG_YES - config.OFFLINE_YES == {"on"}
    assert config.env_flag({"PHIUTO_OFFLINE": "on"}, "PHIUTO_OFFLINE", yes=config.OFFLINE_YES) is False
    assert config.env_flag({"PHIUTO_OFFLINE": "yes"}, "PHIUTO_OFFLINE", yes=config.OFFLINE_YES) is True


def test_text_and_list_values_are_stripped_and_blank_is_absent():
    assert config.env_text({"K": "  x "}, "K") == "x" and config.env_text({"K": "  "}, "K", "d") == "d"
    assert config.env_text({}, "K", "d") == "d"
    assert config.env_list({"K": " a, ,b ,,c "}, "K") == ["a", "b", "c"] and config.env_list({}, "K") == []
    assert config.env_list({"K": "a;b"}, "K", ";") == ["a", "b"]


def test_the_register_sidecar_reads_its_flags_in_the_same_words_as_the_server():
    """``deploy/register-sync.py`` is stdlib-only and repeats the two sets; the day they drift, a sidecar that thinks
    it is offline (or online) disagrees with the server about the same variable."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("register_sync", config.BACKEND_DIR / "deploy" / "register-sync.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.FLAG_YES == config.FLAG_YES and module.OFFLINE_YES == config.OFFLINE_YES


def test_no_module_spells_the_truthy_set_out_again():
    """The set was written four times (config, hosting, server, the sidecar) and had drifted: one place now — the last
    copy, ``server.py``'s read of ``PHIUTO_ALLOW_LAN``, went with B4 (``config.env_flag``)."""
    import re
    literal = re.compile(r"""\{\s*["']1["']\s*,\s*["']true["']""")
    # every module, the packages' too (api/, studies/, evalkit/): a module moved into one stays under the rule (R4)
    package = config.BACKEND_DIR / "phiuto"
    offenders = {str(p.relative_to(package)) for p in sorted(package.rglob("*.py")) if p != package / "config.py"
                 and literal.search(p.read_text(encoding="utf-8"))}
    assert not offenders, offenders


def test_the_boot_reads_offline_in_the_same_words_as_the_settings_do():
    """A hosted server missing its legal links boots only offline (fixtures). ``hosting`` and ``config`` must agree on what
    offline is: "on" boots neither way, "yes" and "1" both."""
    from phiuto.hosting import HostingConfigError, load_hosting
    from tests.test_hosting import GOOD
    bare = {k: v for k, v in GOOD.items() if k not in ("PHIUTO_TERMS_URL", "PHIUTO_PRIVACY_URL")}
    for word, boots in (("on", False), ("yes", True), ("1", True), ("true", True), ("", False)):
        if boots:
            load_hosting({**bare, "PHIUTO_OFFLINE": word})
        else:
            with pytest.raises(HostingConfigError, match="PHIUTO_TERMS_URL"):
                load_hosting({**bare, "PHIUTO_OFFLINE": word})
        assert config.env_flag({"PHIUTO_OFFLINE": word}, "PHIUTO_OFFLINE", yes=config.OFFLINE_YES) is boots


@pytest.mark.parametrize("word, offline", [("on", False), ("yes", True), ("1", True), ("true", True), ("off", False), ("", False)])
def test_the_settings_read_offline_and_the_other_flags_by_their_sets(monkeypatch, tmp_path, word, offline):
    env = {"PHIUTO_OFFLINE": word, "PHIUTO_RENDER": "off", "PHIUTO_STEALTH": "on", "PHIUTO_DATA_DIR": str(tmp_path),
           "PHIUTO_PROXIES": " http://a:1 , ,http://b:2 "}
    monkeypatch.setattr(config, "load_env", lambda: dict(env))
    s = config.get_settings()
    assert s.offline is offline and s.render is False and s.stealth is True        # "on" is a yes for everything but offline
    assert s.stealth_proxies == ["http://a:1", "http://b:2"] and s.registers is True and s.linkedin_lookup is True


def test_gpt_6_1_sol_is_priced_as_the_pricing_page_lists_it_not_as_an_unknown_model():
    # developers.openai.com/api/docs/pricing 2026-10-06: input 2.00, cached input 0.10, output 10.00 per 1M tokens
    from phiuto.config import PRICES_USD, price_for
    assert PRICES_USD["gpt-6.1-sol"] == (2.0, 0.1, 10.0) and price_for("gpt-6.1-sol") == (2.0, 0.1, 10.0)
    assert price_for("gpt-6.1-sol-2026-10-01") == (2.0, 0.1, 10.0)       # a dated snapshot prices as its family


@pytest.mark.parametrize("word, cap", [("5000", 1000), ("1e9", 1000), ("-5", 0), ("200", 200), ("", 60)])
def test_the_free_search_query_cap_is_bounded_both_ways(monkeypatch, tmp_path, word, cap):
    """A typo in the one number that bounds a run's free searches must not lift the bound off (or make it negative)."""
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_SEARCH_QUERY_CAP": word, "PHIUTO_DATA_DIR": str(tmp_path)})
    assert config.get_settings().search_query_cap == cap
