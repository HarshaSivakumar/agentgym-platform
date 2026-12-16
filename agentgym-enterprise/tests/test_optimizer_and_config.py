from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentgym_enterprise.config import build_chat_model
from agentgym_enterprise.optimizer import PromptOptimizer


class OptimizerAndConfigTests(unittest.TestCase):
    def test_optimizer_accepts_only_non_regressing_validation_gains(self) -> None:
        train_scores = {"v0": 0.5, "v1_regress": 0.4, "v2_tie": 0.5, "v3_win": 0.7}
        val_scores = {"v0": 0.5, "v1_regress": 0.9, "v2_tie": 0.5, "v3_win": 0.8}
        final_scores = {"v0": 0.4, "v3_win": 0.9}
        candidates = iter(["v1_regress", "v2_tie", "v3_win"])

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "opt.json"
            optimizer = PromptOptimizer(state_path)
            result = optimizer.run(
                initial_prompt="v0",
                score_prompt=lambda p: train_scores[p],
                validation_score_prompt=lambda p: val_scores[p],
                final_score_prompt=lambda p: final_scores[p],
                proposer=lambda *_: next(candidates),
                iterations=3,
            )

            self.assertEqual(result.best_prompt, "v3_win")
            self.assertEqual(result.best_score, 0.8)
            self.assertEqual(result.best_train_score, 0.7)
            self.assertFalse(result.history[1]["accepted"])
            self.assertFalse(result.history[2]["accepted"])
            self.assertTrue(result.history[3]["accepted"])
            self.assertEqual(result.final_assessment["original_score"], 0.4)
            self.assertEqual(result.final_assessment["selected_score"], 0.9)

            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved), 4)

    def test_build_chat_model_supports_gateway_base_url_and_ignores_blank_overrides(self) -> None:
        env = {
            "OPENAI_API_KEY": "test-token",
            "OPENAI_MODEL": "gpt-test",
            "OPENAI_BASE_URL": "https://gateway.internal.local/v1",
            "OPTIMIZER_API_KEY": "",
            "OPTIMIZER_MODEL": "",
            "OPTIMIZER_BASE_URL": "",
            "OPTIMIZER_AZURE_OPENAI_ENDPOINT": "",
        }
        with patch.dict(os.environ, env, clear=True):
            with patch("agentgym_enterprise.config.load_environment"):
                model = build_chat_model(temperature=0.1)
                opt_model = build_chat_model(temperature=0.7, optimizer=True)
                self.assertEqual(model.model, "gpt-test")
                self.assertEqual(opt_model.model, "gpt-test")
                self.assertEqual(str(model.client.base_url).rstrip("/"), "https://gateway.internal.local/v1")
                self.assertEqual(str(opt_model.client.base_url).rstrip("/"), "https://gateway.internal.local/v1")

    def test_azure_endpoint_prefers_azure_deployment_and_key(self) -> None:
        env = {
            "OPENAI_API_KEY": "wrong-openai-key",
            "OPENAI_MODEL": "wrong-openai-model",
            "AZURE_OPENAI_API_KEY": "azure-key",
            "AZURE_OPENAI_DEPLOYMENT": "my-azure-dep",
            "AZURE_OPENAI_ENDPOINT": "https://example.services.ai.azure.com/openai/v1/responses",
        }
        with patch.dict(os.environ, env, clear=True):
            with patch("agentgym_enterprise.config.load_environment"):
                model = build_chat_model(temperature=0.1)
                self.assertEqual(model.model, "my-azure-dep")
                self.assertEqual(model.client.api_key, "azure-key")


if __name__ == "__main__":
    unittest.main()
