import pytest
from fixtures.make_samples import make_samples


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    return make_samples(tmp_path_factory.mktemp("s"))
