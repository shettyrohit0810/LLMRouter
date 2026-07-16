import os

import pytest


@pytest.fixture(scope="session")
def repo_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def train_config(repo_root):
    def _get(router_name):
        return os.path.join(repo_root, "configs", "model_config_train", f"{router_name}.yaml")

    return _get


@pytest.fixture
def test_config(repo_root):
    def _get(router_name):
        return os.path.join(repo_root, "configs", "model_config_test", f"{router_name}.yaml")

    return _get
