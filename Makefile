PYTHON ?= python3
UNITTEST = $(PYTHON) -B -m unittest

.PHONY: test test-fast

test:
	$(UNITTEST) test_tools

# Short end-to-end checks. Keep codec matrices and stress cases in test.
test-fast:
	$(UNITTEST) test_tools.Common test_tools.Anim.test_dry_run \
		test_tools.Anim.test_alpha test_tools.Shot.test_region \
		test_tools.Shot.test_alpha_only test_tools.Shot.test_ignore_rect \
		test_tools.Loop.test_period test_tools.Loop.test_acrossfade
