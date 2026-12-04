import io
import logging
import os
import re
import sys
import time

import pytest

import fsboot
import fsbc.logging as fslog

LINE = r"^\[\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z\] - "


@pytest.fixture
def log_env(tmp_path):
    root = logging.getLogger()
    boot = logging.getLogger("fsboot")
    saved = (
        root.handlers[:],
        root.level,
        sys.stdout,
        sys.stderr,
        fsboot.get("debug_logging"),
        boot.handlers[:],
    )
    fsboot.set("debug_logging", "")
    yield tmp_path
    for handler in root.handlers[:]:
        root.removeHandler(handler)
    sys.stdout = fslog._release_capture(sys.stdout)
    sys.stderr = fslog._release_capture(sys.stderr)
    root.handlers[:] = saved[0]
    root.setLevel(saved[1])
    sys.stdout, sys.stderr = saved[2], saved[3]
    fsboot.set("debug_logging", saved[4])
    boot.handlers[:] = saved[5]
    logging.captureWarnings(False)


def setup(tmp_path):
    console = io.StringIO()
    fslog.setup_logging("Test.log.txt", str(tmp_path), console=console)
    return console


def read_lines(tmp_path):
    sys.stdout.flush()
    path = os.path.join(tmp_path, "Test.log.txt")
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def test_utc_timestamp_has_milliseconds_and_z():
    assert fslog.utc_timestamp(1796246302.7916) == "2026-12-02T21:18:22.791Z"


def test_info_record_appears_once_in_each_output(log_env):
    console = setup(log_env)
    logging.getLogger("launcher.settings").info("Loading from %s", "/x")
    pattern = LINE + r"INFO launcher\.settings: Loading from /x$"
    file_lines = [x for x in read_lines(log_env) if "Loading from" in x]
    console_lines = [
        x for x in console.getvalue().splitlines() if "Loading from" in x
    ]
    assert len(file_lines) == 1 and re.match(pattern, file_lines[0])
    assert len(console_lines) == 1 and re.match(pattern, console_lines[0])


def test_debug_only_reaches_console_with_debug_flag(log_env):
    console = setup(log_env)
    logging.getLogger("a").debug("quiet detail")
    assert "quiet detail" not in console.getvalue()
    assert any("DEBUG a: quiet detail" in x for x in read_lines(log_env))

    fsboot.set("debug_logging", "1")
    console = setup(log_env)
    logging.getLogger("a").debug("loud detail")
    assert "DEBUG a: loud detail" in console.getvalue()


def test_boot_records_before_setup_are_replayed(log_env):
    boot = logging.getLogger("fsboot")
    if fsboot.early_records not in boot.handlers:
        boot.addHandler(fsboot.early_records)
    fsboot.early_records.records.clear()
    boot.debug("early detail")
    boot.info("early info")
    # Pin the event time so the check can't pass by landing in the same
    # millisecond as the write.
    fsboot.early_records.records[-1].created = 0.0
    fsboot.set("debug_logging", "1")
    console = setup(log_env)
    boot.debug("late detail")
    file_text = "\n".join(read_lines(log_env))
    for text in (console.getvalue(), file_text):
        assert text.count("DEBUG fsboot: early detail") == 1
        assert text.count("INFO fsboot: early info") == 1
        assert text.count("DEBUG fsboot: late detail") == 1
    assert fsboot.early_records.records == []
    # The file shows when the event happened, as the console does.
    for text in (console.getvalue(), file_text):
        assert "[1970-01-01T00:00:00.000Z] - INFO fsboot: early info" in text


def test_early_warning_is_shown_in_the_standard_format(log_env, capsys):
    boot = logging.getLogger("fsboot")
    if fsboot.early_records not in boot.handlers:
        boot.addHandler(fsboot.early_records)
    # Keep the boot records; the fixture restores the handlers afterwards.
    saved_records = fsboot.early_records.records[:]
    try:
        boot.warning("probe")
    finally:
        fsboot.early_records.records[:] = saved_records
    lines = capsys.readouterr().err.splitlines()
    pattern = LINE + r"WARNING fsboot: probe$"
    assert len(lines) == 1 and re.match(pattern, lines[0])


def early_record(msg, args=(), exc_info=None):
    return logging.LogRecord(
        "fsboot", logging.WARNING, __file__, 1, msg, args, exc_info
    )


def test_early_warning_keeps_its_traceback(monkeypatch, capsys):
    monkeypatch.setattr(fsboot.early_records, "records", [])
    try:
        raise ValueError("boom")
    except ValueError:
        record = early_record("probe", exc_info=sys.exc_info())
    fsboot.early_records.emit(record)
    err = capsys.readouterr().err
    assert "Traceback (most recent call last)" in err
    assert "ValueError: boom" in err


def test_badly_formed_early_warning_does_not_raise(monkeypatch, capsys):
    monkeypatch.setattr(fsboot.early_records, "records", [])
    fsboot.early_records.emit(early_record("%d", ("not a number",)))
    assert "--- Logging error ---" in capsys.readouterr().err


def test_print_gets_the_timestamp_prefix_in_the_file(log_env):
    setup(log_env)
    print("plain print")
    lines = [x for x in read_lines(log_env) if "plain print" in x]
    assert len(lines) == 1 and re.match(LINE + "plain print$", lines[0])


def test_secrets_are_masked_in_both_outputs(log_env):
    console = setup(log_env)
    log = logging.getLogger("s")
    log.info("starting with password=hunter2")
    log.info(f"args {['--password=hunter2']}")
    log.info(f"{'"host_token": "abc"'}")
    log.info("author wrote tokens: 3")
    for text in (console.getvalue(), "\n".join(read_lines(log_env))):
        assert "hunter2" not in text and "abc" not in text
        assert "starting with password=***" in text
        assert "author wrote tokens: 3" in text


def test_auth_header_credentials_and_escaped_quotes_are_masked(log_env):
    console = setup(log_env)
    log = logging.getLogger("s")
    log.info("Authorization: Bearer abc123 sent")
    log.info("Authorization: Basic dXNlcjpwYXNz")
    log.info(f"{'{"password": "hun\\"ter2 more"}'}")
    for text in (console.getvalue(), "\n".join(read_lines(log_env))):
        assert "abc123" not in text and "dXNlcjpwYXNz" not in text
        assert "ter2" not in text and "more" not in text
        assert "Authorization: *** sent" in text


def test_secrets_in_tracebacks_and_stacks_are_masked(log_env):
    console = setup(log_env)
    log = logging.getLogger("s")
    try:
        raise ValueError("bad password=hunter2")
    except ValueError:
        log.exception("failed")
    log.info("stack check", stack_info=True)  # password=swordfish
    for text in (console.getvalue(), "\n".join(read_lines(log_env))):
        assert "ValueError: bad password=***" in text
        assert "hunter2" not in text and "swordfish" not in text


def test_quoted_arguments_with_spaces_or_commas_are_fully_masked():
    text = fslog.redact_secrets(
        "args = ['/srv', '--password=hun ter2', \"--password=a,b c\", '--x']"
    )
    assert "ter2" not in text and "b c" not in text
    assert "'--password=***'" in text and '"--password=***"' in text
    assert "'/srv'" in text and "'--x'" in text
    text = fslog.redact_secrets("['--settings:database-password=two words']")
    assert text == "['--settings:database-password=***']"


def test_is_secret_key_matches_the_same_words_as_redaction():
    for name in ("netplay_password", "GITHUB_TOKEN", "host_token_2", "Email"):
        assert fslog.is_secret_key(name)
    for name in ("author", "x_tokens", "floppy_drive_0", "passwordless"):
        assert not fslog.is_secret_key(name)


def test_long_keys_without_a_separator_do_not_stall():
    start = time.perf_counter()
    for text in ("password" + "_a1" * 300, "/plugins/" + "x_" * 5000):
        assert fslog.redact_secrets(text) == text
    assert time.perf_counter() - start < 1.0


def test_secret_in_record_args_is_masked(log_env):
    console = setup(log_env)
    logging.getLogger("s").info("--password=%s", "hunter2")
    assert "hunter2" not in console.getvalue()
    assert "--password=***" in console.getvalue()


def test_setup_twice_does_not_duplicate_lines(log_env):
    setup(log_env)
    console = setup(log_env)
    logging.getLogger("t").info("only once")
    assert console.getvalue().count("only once") == 1
    assert sum("only once" in x for x in read_lines(log_env)) == 1


def test_noisy_loggers_are_capped_at_warning(log_env):
    console = setup(log_env)
    logging.getLogger("urllib3.connectionpool").debug("pool chatter")
    assert "pool chatter" not in console.getvalue()
    assert not any("pool chatter" in x for x in read_lines(log_env))


def test_console_still_works_when_the_log_file_cannot_open(log_env):
    console = io.StringIO()
    missing = os.path.join(log_env, "missing")
    fslog.setup_logging("Test.log.txt", missing, console=console)
    logging.getLogger("c").info("still here")
    assert "INFO c: still here" in console.getvalue()
