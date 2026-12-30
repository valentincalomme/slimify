"""Settings of Hypothesis for the tests in this folder."""

from hypothesis import HealthCheck, settings

# The directory of a test stays the same for all examples, and each one overwrites
# the files of the one before.
same_directory = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
