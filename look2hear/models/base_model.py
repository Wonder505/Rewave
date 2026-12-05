###
# Author: Kai Li
# Date: 2021-06-17 23:08:32
# LastEditors: Please set LastEditors
# LastEditTime: 2022-05-26 18:06:22
###
# Adapted from Apollo by Kai Li and Yi Luo / Look2Hear (CC BY-SA 4.0).
# Changes and attribution: ../../THIRD_PARTY_NOTICES.md
from collections.abc import Mapping

import torch
import torch.nn as nn

from huggingface_hub import PyTorchModelHubMixin


class CheckpointError(ValueError):
    """The file is not an Apollo checkpoint this code can load safely."""


class _InertMetadata:
    """Stand-in for every non-tensor object a checkpoint pickles.

    Apollo checkpoints carry OmegaConf configs and version objects next to the
    weights. Loading them as this inert class means no class or function named
    in the file is ever called, while the tensors load normally.
    """

    def __new__(cls, *args, **kwargs):
        return super().__new__(cls)

    def __init__(self, *args, **kwargs):
        pass

    def __setstate__(self, state):
        pass


def load_checkpoint(path):
    """Load an Apollo checkpoint without executing code from its pickle."""
    try:
        names = torch.serialization.get_unsafe_globals_in_checkpoint(path)
    except (RuntimeError, ValueError, OSError):
        names = []
    try:
        with torch.serialization.safe_globals([(_InertMetadata, name) for name in names]):
            conf = torch.load(path, map_location="cpu", weights_only=True)
    except Exception as error:
        raise CheckpointError(f"Not a loadable Apollo checkpoint: {path}") from error
    state = conf.get("state_dict") if isinstance(conf, dict) else None
    if (
        not isinstance(conf.get("model_name") if isinstance(conf, dict) else None, str)
        or not isinstance(state, Mapping)
        or not state
        or not all(isinstance(key, str) and isinstance(value, torch.Tensor) for key, value in state.items())
    ):
        raise CheckpointError(f"Not an Apollo checkpoint: {path}")
    return conf


def _unsqueeze_to_3d(x):
    """Normalize shape of `x` to [batch, n_chan, time]."""
    if x.ndim == 1:
        return x.reshape(1, 1, -1)
    elif x.ndim == 2:
        return x.unsqueeze(1)
    else:
        return x


def pad_to_appropriate_length(x, lcm):
    values_to_pad = int(x.shape[-1]) % lcm
    if values_to_pad:
        appropriate_shape = x.shape
        padded_x = torch.zeros(
            list(appropriate_shape[:-1])
            + [appropriate_shape[-1] + lcm - values_to_pad],
            dtype=torch.float32,
        ).to(x.device)
        padded_x[..., : x.shape[-1]] = x
        return padded_x
    return x


class BaseModel(nn.Module, PyTorchModelHubMixin, repo_url="https://github.com/JusperLee/Apollo", pipeline_tag="audio-to-audio"):
    def __init__(self, sample_rate, in_chan=1):
        super().__init__()
        self._sample_rate = sample_rate
        self._in_chan = in_chan

    def forward(self, *args, **kwargs):
        raise NotImplementedError

    def sample_rate(self,):
        return self._sample_rate

    @staticmethod
    def load_state_dict_in_audio(model, pretrained_dict):
        model_dict = model.state_dict()
        update_dict = {}
        for k, v in pretrained_dict.items():
            if "audio_model" in k:
                update_dict[k[12:]] = v
        model_dict.update(update_dict)
        model.load_state_dict(model_dict)
        return model

    @staticmethod
    def from_pretrain(pretrained_model_conf_or_path, *args, **kwargs):
        from . import get

        conf = load_checkpoint(pretrained_model_conf_or_path)
        model_class = get(conf["model_name"])
        if not (isinstance(model_class, type) and issubclass(model_class, BaseModel)) or model_class is BaseModel:
            raise CheckpointError(f"Unsupported model in checkpoint: {conf['model_name']}")
        model = model_class(*args, **kwargs)
        model.load_state_dict(conf["state_dict"])
        return model

    def serialize(self):
        import pytorch_lightning as pl  # Not used in torch.hub

        model_conf = dict(
            model_name=self.__class__.__name__,
            state_dict=self.get_state_dict(),
            model_args=self.get_model_args(),
        )
        # Additional infos
        infos = dict()
        infos["software_versions"] = dict(
            torch_version=torch.__version__, pytorch_lightning_version=pl.__version__,
        )
        model_conf["infos"] = infos
        return model_conf

    def get_state_dict(self):
        """In case the state dict needs to be modified before sharing the model."""
        return self.state_dict()

    def get_model_args(self):
        """Should return args to re-instantiate the class."""
        raise NotImplementedError
