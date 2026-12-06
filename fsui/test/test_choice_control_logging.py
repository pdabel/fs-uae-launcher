import logging

from fsui.test.WidgetTestCase import WidgetTestCase
from launcher.ui.options import ChoiceControl


class _Options:
    """Stands in for LauncherConfig, holding a single value."""

    def __init__(self, value):
        self.value = value

    def get(self, key):
        return "" if key.startswith("__implicit_") else self.value

    def add_listener(self, listener):
        pass

    def remove_listener(self, listener):
        pass


class TestChoiceControlLogging(WidgetTestCase):
    def logged_levels(self, value, **kwargs):
        self.setup_dialog()
        with self.assertLogs("launcher.ui.options", logging.DEBUG) as logs:
            ChoiceControl(
                self.dialog,
                _Options(value),
                "cpu",
                [("1", "One")],
                **kwargs,
            )
        self.run_dialog()
        return {
            record.levelno
            for record in logs.records
            if record.msg.startswith("Could not find value")
        }

    def test_unsupported_value_warns(self):
        self.assertEqual(self.logged_levels("bogus"), {logging.WARNING})

    def test_unset_value_stays_at_debug(self):
        # With a checkbox there is no "Auto" entry, so "" is not a choice.
        self.assertEqual(
            self.logged_levels("", use_checkbox=True), {logging.DEBUG}
        )
