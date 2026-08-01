from django.test.runner import DiscoverRunner


class BackendDiscoverRunner(DiscoverRunner):
    """Discover backend tests without importing package directories as tests."""

    default_test_labels = (
        "core.tests",
        "cost_control.tests",
    )

    def build_suite(self, test_labels=None, **kwargs):
        labels = test_labels or self.default_test_labels
        return super().build_suite(labels, **kwargs)
