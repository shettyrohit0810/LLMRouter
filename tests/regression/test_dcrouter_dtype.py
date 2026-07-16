import os

import pytest
import torch


CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "configs",
    "model_config_train",
    "dcrouter.yaml",
)


def test_compute_similarity_handles_mismatched_dtypes():
    """
    Fast, isolated unit test -- the PRIMARY regression test for the Phase
    1-verified fp16/fp32 dtype mismatch in RouterModule.compute_similarity
    (llmrouter/models/routerdc/dcmodel.py:82). Exercises the exact fixed
    code path directly with synthetic tensors, without needing the full
    backbone/training pipeline.
    """
    from llmrouter.models.routerdc.dcmodel import RouterModule

    module = RouterModule(backbone=torch.nn.Identity(), hidden_state_dim=8, node_size=3)

    input1_fp16 = torch.randn(4, 8, dtype=torch.float16)
    input2_fp32 = module.embeddings.weight  # float32 by construction

    # Before the fix, this raised:
    # RuntimeError: expected m1 and m2 to have the same dtype, but got: c10::Half != float
    result = module.compute_similarity(input1_fp16, input2_fp32)
    assert result.shape == (4, 3)
    assert not torch.isnan(result).any()


class _TinyFakeBackbone(torch.nn.Module):
    """
    Stand-in for the real DebertaV2Model backbone, used only in the
    integration test below. Reproduces the exact condition that triggered
    the original bug -- a backbone producing fp16 hidden states while
    RouterModule.embeddings stays fp32 -- without paying for a real
    transformer's forward/backward pass over long padded sequences (the
    actual cost driver; see the integration test's docstring for the
    isolation history).
    """

    def __init__(self, hidden_dim: int):
        super().__init__()
        self.hidden_dim = hidden_dim
        # A real (tiny) learnable parameter so autograd has something to
        # backprop through, keeping the training-step mechanics genuine.
        self._proj = torch.nn.Linear(1, hidden_dim, dtype=torch.float16)

    def forward(self, input_ids=None, attention_mask=None, **kwargs):
        batch_size, seq_len = input_ids.shape
        seed = input_ids[:, :1].to(torch.float16)  # (batch, 1), keeps it deterministic-ish
        token_hidden = self._proj(seed).unsqueeze(1).expand(batch_size, seq_len, self.hidden_dim)
        return {"last_hidden_state": token_hidden}


@pytest.mark.integration
def test_dcrouter_trains_one_step_on_cpu_without_dtype_error():
    """
    Lightweight integration test: the real DCRouter/DCTrainer/RouterModule
    classes and the real training loop mechanics (DataLoader, optimizer
    step, loss_func), with the smallest valid configuration needed to
    exercise compute_similarity's dtype fix inside that real pipeline.

    Isolation history (why it looks like this, not a full real run):
    - A full single training step (real backbone, real ~5600-sample
      dataset, default training_steps) was killed after exceeding 10
      minutes. Diagnosis: DCRouter *construction* is fast (~3s, measured
      directly) -- the cost is the real DeBERTa backbone's forward/backward
      pass over 512-token padded sequences, which is expensive per batch
      regardless of step count or how few samples are in that batch.
    - Truncating the dataset to 8-32 samples didn't fix this (confirmed:
      still 60s+, since the per-sample sequence-length cost dominates, not
      sample count) and separately broke the auxiliary cluster-contrastive
      loss term, which needs multiple distinct clusters represented in a
      batch to form contrastive pairs -- an unrelated dataset-size/
      clustering precondition of loss_func, not a bug, so it's disabled
      here (sample_loss_weight = cluster_loss_weight = 0) rather than
      worked around by growing the sample count back up.
    - The actual fix: replace the real DebertaV2Model backbone with
      `_TinyFakeBackbone`, which reproduces the exact fp16-hidden-state /
      fp32-embeddings condition that caused the original crash, without any
      real transformer computation. This is the smallest valid
      configuration that still exercises the real
      DCTrainer.train -> RouterModule.forward -> compute_similarity ->
      loss_func.compute_sample_llm_loss path end-to-end.

    The full real-backbone, full-dataset, default-training_steps workflow
    remains available as a manual/benchmark check
    (llmrouter train --router dcrouter --config
    configs/model_config_train/dcrouter.yaml) but is intentionally not a
    required CI regression test given its multi-minute CPU cost.
    """
    from llmrouter.models.routerdc.router import DCRouter
    from llmrouter.models.routerdc.trainer import DCTrainer

    router = DCRouter(CONFIG)
    router.train_dataset.data = router.train_dataset.data[:4]
    router.model.backbone = _TinyFakeBackbone(hidden_dim=router.model.hidden_state_dim)

    trainer = DCTrainer(router=router, device="cpu")
    trainer.training_steps = 1
    trainer.sample_loss_weight = 0
    trainer.cluster_loss_weight = 0
    trainer.train()  # should not raise the dtype RuntimeError
