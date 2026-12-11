"""Download the official Apollo weights (Hugging Face: JusperLee/Apollo, CC BY-SA 4.0) and store them as a
plain tensor file that loads with torch.load(weights_only=True). Used by the build; run once by hand too.

    python tools/fetch_apollo.py [path/to/pytorch_model.bin] [out.pt]
"""
import io
import pickle
import sys
import types
from pathlib import Path

import torch

OUT = Path(__file__).resolve().parents[1] / "repress" / "weights" / "apollo.pt"


def load_checkpoint(path):
    """The published file is a Lightning checkpoint that pickles training objects we don't have.
    Unpickle with stand-ins for those; only the tensors in state_dict are kept."""
    class _Any:
        def __init__(self, *a, **k): pass
        def __setstate__(self, st): self.__dict__["_st"] = st
        def __call__(self, *a, **k): return _Any()

    class _Unp(pickle.Unpickler):
        def find_class(self, mod, name):
            try:
                return super().find_class(mod, name)
            except Exception:
                return _Any

    pm = types.ModuleType("pm")
    pm.Unpickler = _Unp
    pm.load = lambda f, **kw: _Unp(f, **kw).load()
    return torch.load(path, map_location="cpu", weights_only=False, pickle_module=pm)


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else None
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    if not src:
        from huggingface_hub import hf_hub_download
        src = hf_hub_download("JusperLee/Apollo", "pytorch_model.bin")
    ck = load_checkpoint(src)
    sd = ck["state_dict"] if "state_dict" in ck else ck
    sd = {k[len("audio_model."):] if k.startswith("audio_model.") else k: v for k, v in sd.items()
          if isinstance(v, torch.Tensor)}
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from repress.apollo.model import Apollo
    m = Apollo(sr=44100, win=20, feature_dim=256, layer=6)
    missing, unexpected = m.load_state_dict(sd, strict=False)
    if missing:
        raise SystemExit(f"weights do not fit the model: missing {missing[:5]}")
    sd = {k: v.contiguous() for k, v in m.state_dict().items()}
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": sd, "config": {"sr": 44100, "win": 20, "feature_dim": 256, "layer": 6},
                "source": "https://huggingface.co/JusperLee/Apollo (CC BY-SA 4.0)"}, out)
    print(f"{out} ({out.stat().st_size // 1_000_000} MB), {len(sd)} tensors; ignored: {len(unexpected)}")


if __name__ == "__main__":
    main()
