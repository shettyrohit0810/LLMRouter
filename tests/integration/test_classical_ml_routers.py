"""
Integration tests for the classical-ML routers (KNN/SVM/MF/MLP/Elo): train
against the real example data, then confirm inference returns a routed
model name. Each of these was confirmed working in Phase 0/1 and trains in
single-digit seconds on CPU.
"""

import pytest


@pytest.mark.integration
def test_knnrouter_train_and_infer(train_config, test_config):
    from llmrouter.models.knnrouter.router import KNNRouter
    from llmrouter.models.knnrouter.trainer import KNNRouterTrainer

    router = KNNRouter(train_config("knnrouter"))
    trainer = KNNRouterTrainer(router=router, device="cpu")
    trainer.train()

    infer_router = KNNRouter(test_config("knnrouter"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert result.get("model_name") or result.get("predicted_llm")


@pytest.mark.integration
def test_svmrouter_train_and_infer(train_config, test_config):
    from llmrouter.models.svmrouter.router import SVMRouter
    from llmrouter.models.svmrouter.trainer import SVMRouterTrainer

    router = SVMRouter(train_config("svmrouter"))
    trainer = SVMRouterTrainer(router=router, device="cpu")
    trainer.train()

    infer_router = SVMRouter(test_config("svmrouter"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert result.get("model_name") or result.get("predicted_llm")


@pytest.mark.integration
def test_mfrouter_train_and_infer(train_config, test_config):
    from llmrouter.models.mfrouter.router import MFRouter
    from llmrouter.models.mfrouter.trainer import MFRouterTrainer

    router = MFRouter(train_config("mfrouter"))
    trainer = MFRouterTrainer(router=router, device="cpu")
    trainer.train()

    infer_router = MFRouter(test_config("mfrouter"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert result.get("model_name") or result.get("predicted_llm")


@pytest.mark.integration
def test_mlprouter_train_and_infer(train_config, test_config):
    from llmrouter.models.mlprouter.router import MLPRouter
    from llmrouter.models.mlprouter.trainer import MLPTrainer

    router = MLPRouter(train_config("mlprouter"))
    trainer = MLPTrainer(router=router, device="cpu")
    trainer.train()

    infer_router = MLPRouter(test_config("mlprouter"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert result.get("model_name") or result.get("predicted_llm")


@pytest.mark.integration
def test_elorouter_train_and_infer(train_config, test_config):
    from llmrouter.models.elorouter.router import EloRouter
    from llmrouter.models.elorouter.trainer import EloRouterTrainer

    router = EloRouter(train_config("elorouter"))
    trainer = EloRouterTrainer(router=router, device="cpu")
    trainer.train()

    infer_router = EloRouter(test_config("elorouter"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert result.get("model_name") or result.get("predicted_llm")
